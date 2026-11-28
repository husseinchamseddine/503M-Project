"""Fail-closed placeholder. Do NOT treat this as the finished RBAC/ABAC engine.

Build a configurable permission matrix and ABAC policies P1-P4 in this module.
Every new protected route must consult it before acting on a resource.
"""


def authorize(*, subject, action, resource=None):
    # Nothing is permitted by default until permission rules are implemented.
    return False
