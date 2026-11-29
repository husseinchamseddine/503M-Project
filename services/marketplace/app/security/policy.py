"""Central policy decision point; resource attributes must come from trusted server code."""
import json
from pathlib import Path


def decide(*, subject, action, resource=None, matrix=None):
    try:
        if matrix is None:
            matrix = json.loads(Path(__file__).with_name("permissions.json").read_text())
        subject = subject or {"roles": ["ANONYMOUS"]}
        if subject.get("suspended"):
            return False, "account_suspended"
        if subject.get("must_change_credentials") and action not in {"rotate_admin", "logout", "api_docs"}:
            return False, "credential_rotation_required"
        rule = matrix[action]
        if not set(subject["roles"]).intersection(rule["roles"]):
            return False, "RBAC"
        resource = resource or {}
        checks = {
            "P1": lambda: subject["id"] == resource["owner_id"],
            "P2": lambda: resource["target_status"] == "DRAFT" or (
                resource["target_status"] == "PUBLISHED" and subject["verified"] is True),
            "P3": lambda: subject["id"] != resource["seller_id"],
            "P4": lambda: (resource["status"] in {"PAID", "FAILED", "SHIPPED", "DELIVERED"}
                if action in {"buyer_order", "seller_order"} else
                resource["status"] == {"ship_order": "PAID", "deliver_order": "SHIPPED"}[action]),
        }
        for policy in rule["policies"]:
            if not checks[policy]():
                return False, policy
        return True, "+".join(["RBAC", *rule["policies"]])
    except Exception:
        return False, "fail_closed"


def authorize(*, subject, action, resource=None):
    return decide(subject=subject, action=action, resource=resource)[0]
