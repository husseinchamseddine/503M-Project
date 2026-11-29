import re
from flask import Blueprint, request, jsonify, g, abort
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash, check_password_hash
from .. import db
from ..models import User, Session, SellerProfile
from ..security.auth import (protected, rate_limit, audit, create_session, set_cookie, csrf_token,
                             revoke_all, digest, now, COOKIE, subject_for)

bp = Blueprint("accounts", __name__, url_prefix="/api")
# Comparable hash work for unknown accounts. Not a real credential.
DUMMY_HASH = generate_password_hash("not-a-user-password")


def fields(required):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != set(required):
        abort(400, "Invalid request fields")
    if any(not isinstance(v, str) for v in data.values()):
        abort(400, "Expected string fields")
    return data


def clean(value, maximum):
    value = value.strip()
    if not value or len(value) > maximum or any(ord(c) < 32 for c in value):
        abort(400, "Invalid field")
    return value


def email(value):
    value = clean(value, 254).lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        abort(400, "Invalid email")
    return value


def password(value):
    if not 12 <= len(value) <= 128:
        abort(400, "Password must contain 12–128 characters")
    return value


def lock_user(user_id):
    user = db.session.execute(select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True)).scalar_one_or_none()
    if user is None:
        abort(404)
    return user


def lock_actor():
    user = lock_user(g.user.id)
    session = db.session.get(Session, digest(g.token), populate_existing=True)
    if user.suspended or not session or session.revoked_at is not None or session.expires_at <= now():
        abort(401)
    if user.must_change_credentials and request.endpoint not in {"accounts.rotate_admin", "accounts.logout"}:
        abort(403)
    return user


def commit():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        abort(409, "Conflicting account operation")


def profile(user):
    subject = subject_for(user)
    return {"id": user.id, "full_name": user.full_name, "email": user.email,
            "roles": subject["roles"], "verified": subject["verified"],
            "must_change_credentials": user.must_change_credentials}


@bp.post("/auth/register")
@protected("register")
def register():
    rate_limit("register_ip", request.remote_addr or "unknown", 10)
    d = fields({"full_name", "email", "phone", "password"})
    user = User(full_name=clean(d["full_name"],160), email=email(d["email"]),
                phone=clean(d["phone"],40), password_hash=generate_password_hash(password(d["password"])), account_type="BUYER")
    db.session.add(user)
    commit()
    return jsonify(message="Account created"), 201


@bp.post("/auth/login")
@protected("login")
def login():
    user = None
    try:
        rate_limit("login_ip", request.remote_addr or "unknown", 30)
        d = fields({"email", "password"})
        address = d["email"].strip().lower()
        if not 1 <= len(address) <= 254 or len(d["password"]) > 128:
            abort(401, "Invalid credentials")
        rate_limit("login_account", address, 8)
        user = db.session.execute(select(User).where(User.email == address).with_for_update()).scalar_one_or_none()
        valid = check_password_hash(user.password_hash if user else DUMMY_HASH, d["password"])
        if not valid or not user or user.suspended:
            abort(401, "Invalid credentials")
    except HTTPException as exc:
        audit("login", "login", "deny", "rate_limit" if exc.code == 429 else "invalid_credentials", getattr(user,"id",None))
        raise
    token = create_session(user)
    result = profile(user)
    commit()
    audit("login", "login", "allow", actor=user.id)
    return set_cookie(jsonify(user=result, csrf_token=csrf_token(token)), token)


@bp.get("/auth/me")
@protected("me")
def me():
    return jsonify(user=profile(g.user), csrf_token=csrf_token(g.token))


@bp.post("/auth/logout")
@protected("logout")
def logout():
    fields(set())
    lock_actor()
    session = db.session.get(Session, digest(g.token))
    session.revoked_at = now()
    commit()
    response = jsonify(message="Logged out")
    response.delete_cookie(COOKIE, path="/")
    return response


@bp.post("/auth/password")
@protected("change_password")
def change_password():
    d = fields({"current_password", "new_password"})
    user = lock_actor()
    if len(d["current_password"]) > 128 or not check_password_hash(user.password_hash, d["current_password"]):
        abort(403, "Invalid current password")
    user.password_hash = generate_password_hash(password(d["new_password"]))
    revoke_all(user.id)
    token = create_session(user)
    commit()
    audit("account", "change_password", "allow", actor=user.id)
    return set_cookie(jsonify(message="Password changed", csrf_token=csrf_token(token)), token)


@bp.post("/admin/credentials")
@protected("rotate_admin")
def rotate_admin():
    d = fields({"current_password", "new_email", "new_password"})
    user = lock_actor()
    if not user.must_change_credentials:
        abort(409, "Initial credentials already replaced")
    if len(d["current_password"]) > 128 or not check_password_hash(user.password_hash,d["current_password"]):
        abort(403)
    new_email = email(d["new_email"])
    new_password = password(d["new_password"])
    if new_email == user.email or check_password_hash(user.password_hash,new_password):
        abort(400, "Both credentials must change")
    user.email, user.password_hash, user.must_change_credentials = new_email, generate_password_hash(new_password), False
    revoke_all(user.id)
    token = create_session(user)
    commit()
    audit("admin", "rotate_admin", "allow", actor=user.id)
    return set_cookie(jsonify(message="Credentials changed", csrf_token=csrf_token(token)), token)


@bp.post("/seller/apply")
@protected("apply_seller")
def apply_seller():
    d = fields({"store_name"})
    user = lock_actor()
    if db.session.get(SellerProfile,user.id):
        abort(409, "Seller profile already exists")
    db.session.add(SellerProfile(user_id=user.id, store_name=clean(d["store_name"],160), verification_status="UNVERIFIED"))
    commit()
    return jsonify(message="Seller application created"), 201


@bp.post("/admin/sellers/<int:user_id>/verify")
@protected("verify_seller")
def verify_seller(user_id):
    fields(set())
    actor = lock_actor()
    lock_user(user_id)
    seller = db.session.get(SellerProfile,user_id)
    if not seller:
        abort(404)
    seller.verification_status = "VERIFIED"
    commit()
    audit("admin", "verify_seller", "allow", actor=actor.id, resource=str(user_id))
    return jsonify(message="Seller verified")


def set_suspended(user_id, suspended):
    fields(set())
    # Serialize admin operations in the same order to avoid cross-admin lock cycles.
    ids = sorted({g.user.id, user_id})
    for uid in ids:
        lock_user(uid)
    actor = lock_actor()
    target = lock_user(user_id)
    target.suspended = suspended
    if suspended:
        revoke_all(target.id)
    commit()
    audit("admin", "suspend_account" if suspended else "reactivate_account", "allow", actor=actor.id, resource=str(user_id))
    response = jsonify(message="Account suspended" if suspended else "Account reactivated")
    if suspended and actor.id == user_id:
        response.delete_cookie(COOKIE,path="/")
    return response


@bp.post("/admin/users/<int:user_id>/suspend")
@protected("suspend_account")
def suspend(user_id):
    return set_suspended(user_id, True)


@bp.post("/admin/users/<int:user_id>/reactivate")
@protected("reactivate_account")
def reactivate(user_id):
    return set_suspended(user_id, False)
