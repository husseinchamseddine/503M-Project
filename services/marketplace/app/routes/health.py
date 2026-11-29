from flask import Blueprint, jsonify
from ..security.auth import protected

bp = Blueprint("health", __name__)


@bp.get("/api/health")
@protected("health")
def health():
    # Deliberately public, liveness only. Not a security/compliance assertion.
    return jsonify(service="marketplace", status="ok")
