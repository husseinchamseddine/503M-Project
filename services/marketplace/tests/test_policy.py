import pytest
from app.security.policy import decide

BUYER = {"id": 1, "roles": ["BUYER"], "verified": False}
SELLER = {"id": 2, "roles": ["BUYER", "SELLER"], "verified": True}
ADMIN = {"id": 3, "roles": ["ADMIN"]}
FINANCE = {"id": 4, "roles": ["FINANCE"]}

@pytest.mark.parametrize("subject,action,resource,expected,policy", [
    (BUYER,"buyer_order",{"owner_id":1,"status":"PAID"},True,"RBAC+P1+P4"),
    (BUYER,"buyer_order",{"owner_id":9,"status":"PAID"},False,"P1"),
    (SELLER,"create_product",{"target_status":"PUBLISHED"},True,"RBAC+P2"),
    ({**SELLER,"verified":False},"create_product",{"target_status":"PUBLISHED"},False,"P2"),
    ({**SELLER,"verified":False},"create_product",{"target_status":"DRAFT"},True,"RBAC+P2"),
    (SELLER,"checkout",{"seller_id":5},True,"RBAC+P3"),
    (SELLER,"checkout",{"seller_id":2},False,"P3"),
    (SELLER,"ship_order",{"owner_id":2,"status":"PAID"},True,"RBAC+P1+P4"),
    (SELLER,"ship_order",{"owner_id":2,"status":"FAILED"},False,"P4"),
    (BUYER,"deliver_order",{"owner_id":1,"status":"SHIPPED"},True,"RBAC+P1+P4"),
    (BUYER,"deliver_order",{"owner_id":1,"status":"PAID"},False,"P4"),
    (ADMIN,"view_payments",None,False,"RBAC"),
    (FINANCE,"create_coupon",None,True,"RBAC"),
    (FINANCE,"verify_seller",None,False,"RBAC"),
    ({**ADMIN,"must_change_credentials":True},"verify_seller",None,False,"credential_rotation_required"),
    ({**ADMIN,"must_change_credentials":True},"rotate_admin",None,True,"RBAC"),
    ({**BUYER,"suspended":True},"me",None,False,"account_suspended"),
    (None,"browse",None,True,"RBAC"),
    (None,"checkout",None,False,"RBAC"),
    (BUYER,"checkout",{},False,"fail_closed"),
    (BUYER,"unknown",None,False,"fail_closed"),
])
def test_policy(subject,action,resource,expected,policy):
    assert decide(subject=subject,action=action,resource=resource)==(expected,policy)


def test_unknown_policy_fails_closed():
    assert decide(subject=BUYER,action="x",matrix={"x":{"roles":["BUYER"],"policies":["bad"]}})==(False,"fail_closed")
