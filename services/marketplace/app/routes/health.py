from flask import Blueprint, jsonify

bp = Blueprint("health", __name__)


@bp.get("/api/health")
def health():
    # Deliberately public, liveness only. Not a security/compliance assertion.
    return jsonify(service="marketplace", status="ok")
