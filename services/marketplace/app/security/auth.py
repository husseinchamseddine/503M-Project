"""Opaque sessions, CSRF and central request enforcement."""
import hashlib
import hmac
import secrets
import re
from datetime import datetime, timedelta, timezone
from flask import current_app, g, request, abort
from sqlalchemy import select, text, update
from .. import db
from ..models import User, Session, SellerProfile
from .policy import decide, load_matrix, validate_rule

COOKIE = "marketplace_sid"


def now():
    return datetime.now(timezone.utc)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(token):
    return hmac.new(current_app.config["SECRET_KEY"].encode(),
                    ("csrf:" + token).encode(), hashlib.sha256).hexdigest()


def valid_csrf(supplied, token):
    return (isinstance(supplied, str) and re.fullmatch(r"[0-9a-f]{64}", supplied) is not None
            and hmac.compare_digest(supplied, csrf_token(token)))


def subject_for(user):
    profile = db.session.get(SellerProfile, user.id)
    return {"id": user.id, "roles": [user.account_type] + (["SELLER"] if profile else []),
            "verified": bool(profile and profile.verification_status == "VERIFIED"),
            "suspended": user.suspended, "must_change_credentials": user.must_change_credentials}


def audit(event, action, decision=None, policy=None, actor=None, resource=None, *, resource_type=None, reason=None):
    # Structured container logs survive application transaction rollbacks. Never log credentials.
    import json
    current_app.logger.info(json.dumps({"event": event, "action": action, "decision": decision,
        "policy": policy, "actor_id": actor, "resource": resource,
        "resource_type": resource_type, "reason": reason,
        "request_id": getattr(g, "request_id", None), "time": now().isoformat()}))


def protected(action, resource_loader=None):
    """Declare the authorization action for a route; missing declarations deny by default."""
    def decorate(fn):
        fn.security_action = action
        fn.security_resource = resource_loader
        return fn
    return decorate


def audit_authorization(action, decision, policy, reason=None):
    params = request.view_args or {}
    resource_type, resource = None, None
    for param, kind in (("product_id", "product"), ("order_id", "order"), ("user_id", "user")):
        value = params.get(param)
        if type(value) is int and 1 <= value <= 2**63-1:
            resource_type, resource = kind, str(value)
            break
    audit("authorization", action, decision, policy, getattr(g.user, "id", None),
          resource, resource_type=resource_type, reason=reason)


def enforce_request():
    g.request_id = secrets.token_hex(16)
    g.user = None
    g.subject = None
    g.token = None
    # Health is intentionally a liveness-only public endpoint, still policy checked.
    if request.endpoint != "health.health":
        token = request.cookies.get(COOKIE, "")
        if re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
            session = db.session.get(Session, digest(token))
            if session and session.revoked_at is None and session.expires_at > now():
                user = db.session.get(User, session.user_id)
                if user and not user.suspended:
                    g.user, g.token, g.subject = user, token, subject_for(user)
    fn = current_app.view_functions.get(request.endpoint)
    action = getattr(fn, "security_action", None)
    loader = getattr(fn, "security_resource", None)
    # One matrix snapshot for both decisions. Reject unauthorized/forged requests
    # before resource lookup, parsing carts, rate-limit consumption or row locks.
    try:
        matrix = load_matrix()
        rule = matrix[action]
        validate_rule(rule)
        coarse = {action: dict(rule, policies=[])}
    except Exception:
        audit_authorization(action, "deny", "fail_closed", "authorization_error")
        abort(403)
    allowed, policy = decide(subject=g.subject, action=action, matrix=coarse)
    if not allowed:
        audit_authorization(action, "deny", policy,
                            "role_required" if policy == "RBAC" else policy)
        abort(403 if g.user or policy == "fail_closed" else 401)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        if not request.is_json:
            audit_authorization(action, "deny", "json_required", "json_required")
            abort(415)
        if g.token and not valid_csrf(request.headers.get("X-CSRF-Token", ""), g.token):
            audit_authorization(action, "deny", "csrf", "csrf")
            abort(403)
    if any(type(value) is int and not 1 <= value <= 2**63-1
           for value in (request.view_args or {}).values()):
        audit_authorization(action, "deny", "invalid_resource_id", "invalid_resource_id")
        abort(404)
    try:
        resource = loader(**(request.view_args or {})) if loader else None
    except Exception as exc:
        from werkzeug.exceptions import HTTPException
        if isinstance(exc, HTTPException):
            audit_authorization(action, "deny", "resource_unavailable", "resource_unavailable")
            raise
        audit_authorization(action, "deny", "fail_closed", "authorization_error")
        abort(403)
    allowed, policy = decide(subject=g.subject, action=action, resource=resource, matrix=matrix)
    if not allowed:
        audit_authorization(action, "deny", policy, "resource_policy_denied")
        abort(403 if g.user or policy == "fail_closed" else 401)
    audit_authorization(action, "allow", policy)


def create_session(user):
    token = secrets.token_urlsafe(32)
    db.session.add(Session(token_hash=digest(token), user_id=user.id, expires_at=now()+timedelta(hours=8)))
    return token


def set_cookie(response, token):
    response.set_cookie(COOKIE, token, httponly=True, samesite="Strict", path="/",
                        secure=current_app.config["COOKIE_SECURE"], max_age=28800)
    return response


def revoke_all(user_id):
    db.session.execute(update(Session).where(Session.user_id == user_id, Session.revoked_at.is_(None)).values(revoked_at=now()))


def rate_limit(scope, key, limit, seconds=60):
    # PostgreSQL atomic UPSERT, shared by all workers; committed independently of request success.
    bucket = int(now().timestamp()) // seconds
    key_hash = digest(key)
    with db.engine.begin() as conn:
        count = conn.execute(text("""INSERT INTO rate_limits(scope, key_hash, bucket, hits)
            VALUES (:scope,:key,:bucket,1) ON CONFLICT(scope,key_hash,bucket)
            DO UPDATE SET hits=rate_limits.hits+1 RETURNING hits"""),
            {"scope":scope,"key":key_hash,"bucket":bucket}).scalar_one()
    if count > limit:
        audit("rate_limit", scope, "deny", "rate_limit", getattr(g.user, "id", None))
        abort(429)
