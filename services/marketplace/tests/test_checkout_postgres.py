"""Business-rule tests; mocked transport signs responses, gateway tested separately."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from time import monotonic_ns
import json
import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from app import db
from app.models import CheckoutRequest, Coupon, CouponRedemption, Order, Payment, Product, SellerProfile
from app.payment_protocol import fingerprint, signature
from app.security.auth import COOKIE, now
from test_catalog_orders_postgres import shop, mutate, product_data

KEY = 'local-test-payment-key-' + 'a'*40


def setup(shop, monkeypatch):
    app, actors = shop
    app.config['PAYMENT_SIGNING_KEY'] = KEY
    from app.routes import checkout
    calls = []
    def simulator(payload, signed):
        assert signed == signature(KEY,'charge-request-v1',payload)
        calls.append(payload)
        result = dict(charge_id=str(uuid.uuid4()),idempotency_key=payload['idempotency_key'],request_hash=fingerprint(payload),amount_cents=payload['amount_cents'],currency='USD',outcome='APPROVED' if payload['card_label']=='TEST-APPROVE' else 'DECLINED')
        return dict(result=result,signature=signature(KEY,'charge-response-v1',result))
    monkeypatch.setattr(checkout,'gateway_transport',simulator)
    return app, actors, calls


def make_product(a, **kw):
    r = mutate(a['seller'],'POST','/api/seller/products',product_data(status='PUBLISHED',**kw))
    assert r.status_code == 201, r.json
    return r.json['product']['id']


def make_coupon(a, **kw):
    data = dict(code=uuid.uuid4().hex,discount_type='PERCENT',percentage='50',valid_from=(now()-timedelta(days=1)).isoformat(),valid_until=(now()+timedelta(days=1)).isoformat(),max_uses=1)
    data.update(kw)
    if data["discount_type"] == "FIXED":
        data.pop("percentage", None)
    assert mutate(a['buyer'],'POST','/api/finance/coupons',data).status_code == 403
    r = mutate(a['finance'],'POST','/api/finance/coupons',data)
    assert r.status_code == 201, r.json
    return r.json['coupon']['code'],r.json['coupon']['id']


def cart(pid, **kw):
    return dict(items=[dict(product_id=pid,quantity=1)],shipping_address='Test address',card_label='TEST-APPROVE',idempotency_key=uuid.uuid4().hex,**kw)


def test_checkout_rules(shop, monkeypatch):
    app,a,calls = setup(shop,monkeypatch)
    pid = make_product(a,price_cents=101,stock=3)
    coupon,cid = make_coupon(a)
    data = cart(pid,coupon_code=coupon)
    assert mutate(a['buyer'],'POST','/api/coupons/validate',dict(items=data['items'],coupon_code=coupon)).json['total_cents'] == 50
    assert mutate(a['seller'],'POST','/api/checkout',data).status_code == 403
    assert mutate(a['buyer'],'POST','/api/checkout',dict(data,total_cents=1)).status_code == 400
    for qty in (-1,0,True,1.5,4):
        assert mutate(a['buyer'],'POST','/api/checkout',dict(data,items=[dict(product_id=pid,quantity=qty)])).status_code in (400,409)
    declined = dict(data,card_label='TEST-DECLINE',idempotency_key=uuid.uuid4().hex)
    r = mutate(a['buyer'],'POST','/api/checkout',declined)
    assert r.status_code == 201 and r.json['order']['status']=='FAILED'
    with app.app_context():
        assert db.session.get(Product,pid).stock == 3
        assert db.session.get(Coupon,cid).used_count == 0
    r = mutate(a['buyer'],'POST','/api/checkout',data)
    assert r.status_code == 201, r.json
    order=r.json['order']; assert order['status']=='PAID' and order['discount_cents']==51 and order['total_cents']==50
    replay=mutate(a['buyer'],'POST','/api/checkout',data)
    assert replay.status_code==200 and replay.json['order']['id']==order['id'] and len(calls)==2
    assert mutate(a['buyer'],'POST','/api/checkout',dict(data,shipping_address='Changed')).status_code==409
    assert mutate(a['buyer'],'POST','/api/checkout',dict(data,idempotency_key=uuid.uuid4().hex)).status_code==409
    assert mutate(a['other'],'POST','/api/checkout',dict(data,idempotency_key=uuid.uuid4().hex)).status_code==409
    with app.app_context():
        assert db.session.get(Product,pid).stock == 2
        assert db.session.get(Coupon,cid).used_count == 1
        assert db.session.get(Payment,order['id']).amount_cents==50
    assert a['buyer'][0].get('/api/finance/payments').status_code==403
    assert a['finance'][0].get('/api/finance/payments').status_code==200


def test_payment_verification(shop,monkeypatch):
    app,a,calls=setup(shop,monkeypatch)
    pid=make_product(a,stock=2)
    from app.routes import checkout
    original=checkout.gateway_transport
    for mode in ('bad_signature','amount','currency','key'):
        def tamper(payload,signed):
            response=original(payload,signed)
            if mode=='bad_signature': response['signature']='0'*64
            else:
                field,value={'amount':('amount_cents',1),'currency':('currency','EUR'),'key':('idempotency_key',str(uuid.uuid4()))}[mode]
                response['result'][field]=value
                response['signature']=signature(KEY,'charge-response-v1',response['result'])
            return response
        monkeypatch.setattr(checkout,'gateway_transport',tamper)
        assert mutate(a['buyer'],'POST','/api/checkout',cart(pid)).status_code==502
    with app.app_context(): assert db.session.get(Product,pid).stock==2


def test_races(shop, monkeypatch):
    app, actors, charges = setup(shop, monkeypatch)
    product = make_product(actors, stock=1)
    buyer, other = actors["buyer"], actors["other"]
    responses = concurrent_checkouts([(buyer, cart(product)), (other, cart(product))])
    assert sorted(response.status_code for response in responses) == [201, 409]
    assert next(response for response in responses if response.status_code == 409).json["error"] == "Insufficient stock"
    winning_order = next(response.json["order"] for response in responses if response.status_code == 201)
    assert winning_order["status"] == "PAID"
    assert len(charges) == 1
    with app.app_context():
        assert db.session.get(Product, product).stock == 0
        assert db.session.get(Payment, winning_order["id"]).outcome == "APPROVED"
        assert db.session.scalar(select(func.count()).select_from(Order).where(
            Order.buyer_id.in_((buyer[2], other[2])))) == 1

    first, second = make_product(actors, stock=1), make_product(actors, stock=1)
    code, coupon_id = make_coupon(actors)
    responses = concurrent_checkouts([(buyer, cart(first, coupon_code=code)),
                                      (other, cart(second, coupon_code=code))])
    assert sorted(response.status_code for response in responses) == [201, 409]
    assert next(response for response in responses if response.status_code == 409).json["error"] == "Coupon unavailable"
    winning_order = next(response.json["order"] for response in responses if response.status_code == 201)
    assert winning_order["status"] == "PAID" and winning_order["discount_cents"] > 0
    assert len(charges) == 2
    with app.app_context():
        assert db.session.get(Coupon, coupon_id).used_count == 1
        assert db.session.scalar(select(func.count()).select_from(CouponRedemption).where(
            CouponRedemption.coupon_id == coupon_id)) == 1
        assert db.session.get(Product, first).stock + db.session.get(Product, second).stock == 1
        assert db.session.get(Payment, winning_order["id"]).outcome == "APPROVED"
        assert db.session.scalar(select(func.count()).select_from(Order).where(
            Order.coupon_id == coupon_id)) == 1


@pytest.mark.parametrize("kind, field, value", [
    ("PERCENT", "percentage", 0),
    ("PERCENT", "percentage", "0.0000"),
    ("PERCENT", "percentage", -1),
    ("PERCENT", "percentage", "100.0001"),
    ("FIXED", "fixed_cents", 0),
    ("FIXED", "fixed_cents", -1),
])
def test_coupon_rejects_invalid_discount(shop, kind, field, value):
    _, actors = shop
    data = dict(code=uuid.uuid4().hex, discount_type=kind, valid_from=now().isoformat(),
                valid_until=(now() + timedelta(days=1)).isoformat(), max_uses=1)
    response = mutate(actors["finance"], "POST", "/api/finance/coupons", dict(data, **{field: value}))
    assert response.status_code == 400
    assert response.json["error"] == ("Invalid percentage" if kind == "PERCENT" else "Invalid fixed discount")


@pytest.mark.parametrize("discount", [{"fixed_cents": 0}, {"percentage": 0}])
def test_database_rejects_zero_discount(shop, discount):
    app, actors = shop
    with app.app_context():
        db.session.add(Coupon(code=uuid.uuid4().hex.upper(),
                              discount_type="FIXED" if "fixed_cents" in discount else "PERCENT",
                              valid_from=now(), valid_until=now() + timedelta(days=1),
                              max_uses=1, created_by=actors["finance"][2], **discount))
        with pytest.raises(IntegrityError, match="ck_coupon_discount"):
            db.session.flush()
        db.session.rollback()


@pytest.mark.parametrize("discount", [
    {"discount_type": "FIXED", "fixed_cents": 500},
    {"percentage": "100.0000"},
])
def test_positive_coupon_can_zero_the_total(shop, monkeypatch, discount):
    _, actors, charges = setup(shop, monkeypatch)
    pid = make_product(actors, price_cents=101)
    coupon, _ = make_coupon(actors, **discount)
    data = cart(pid, coupon_code=coupon)
    preview = mutate(actors["buyer"], "POST", "/api/coupons/validate",
                     {"items": data["items"], "coupon_code": coupon})
    assert preview.json == dict(currency="USD", subtotal_cents=101, total_cents=0, discount_cents=101)
    response = mutate(actors["buyer"], "POST", "/api/checkout", data)
    assert response.status_code == 201, response.json
    assert response.json["order"]["status"] == "PAID"
    assert len(charges) == 1 and charges[0]["amount_cents"] == 0


def test_mixed_seller_cart_audit_and_no_business_changes(shop, monkeypatch, caplog):
    app, actors, charges = setup(shop, monkeypatch)
    first = make_product(actors, stock=3)
    with app.app_context():
        profile = db.session.get(SellerProfile, actors["draft"][2])
        profile.verification_status = "VERIFIED"
        db.session.commit()
    second = make_product({"seller": actors["draft"]}, stock=4)
    coupon, cid = make_coupon(actors)
    data = cart(first, coupon_code=coupon)
    data["items"].append(dict(product_id=second, quantity=1))
    with caplog.at_level("INFO", logger=app.logger.name):
        response = mutate(actors["buyer"], "POST", "/api/checkout", data)
    assert response.status_code == 400
    assert response.json["error"] == "An order must contain products from one seller"
    event, = [event for entry in caplog.records if entry.message.startswith("{")
              and (event := json.loads(entry.message))["event"] == "cart_validation"]
    assert event["decision"] == "deny" and event["action"] == "checkout"
    assert event["reason"] == "mixed_seller_cart" and event["actor_id"] == actors["buyer"][2]
    assert event["request_id"] and event["time"]
    assert data["idempotency_key"] not in caplog.text
    assert not charges
    with app.app_context():
        assert db.session.get(Product, first).stock == 3
        assert db.session.get(Product, second).stock == 4
        assert db.session.get(Coupon, cid).used_count == 0
        assert db.session.get(CouponRedemption, (cid, actors["buyer"][2])) is None
        assert db.session.scalar(select(func.count()).select_from(CheckoutRequest).where(
            CheckoutRequest.buyer_id == actors["buyer"][2])) == 0
        assert db.session.scalar(select(func.count()).select_from(Order).where(
            Order.buyer_id == actors["buyer"][2])) == 0


def concurrent_checkouts(pairs):
    """Release two fixture clients together and verify their request windows overlap."""
    barrier = Barrier(len(pairs))

    def submit(pair):
        actor, data = pair
        barrier.wait(timeout=5)
        start = monotonic_ns()
        response = mutate(actor, "POST", "/api/checkout", data)
        return start, monotonic_ns(), response

    with ThreadPoolExecutor(max_workers=len(pairs)) as pool:
        results = list(pool.map(submit, pairs))
    assert max(start for start, _, _ in results) < min(end for _, end, _ in results)
    origin = min(start for start, _, _ in results)
    print("Checkout fixture windows (ms from first request):",
          [((start-origin)/1e6, (end-origin)/1e6, response.status_code)
           for start, end, response in results])
    return [response for _, _, response in results]


def test_concurrent_duplicate_checkout(shop, monkeypatch):
    app, actors, charges = setup(shop, monkeypatch)
    product = make_product(actors, stock=2)
    buyer, headers, buyer_id = actors["buyer"]
    second_client = app.test_client()
    second_client.set_cookie(COOKIE, buyer.get_cookie(COOKIE).value)
    request_data = cart(product)
    responses = concurrent_checkouts([(actors["buyer"], request_data),
                                      ((second_client, headers, buyer_id), request_data)])
    assert sorted(response.status_code for response in responses) == [200, 201]
    assert len({response.json["order"]["id"] for response in responses}) == 1
    assert len(charges) == 1
    with app.app_context():
        assert db.session.get(Product, product).stock == 1
        assert db.session.scalar(select(func.count()).select_from(Order).where(
            Order.buyer_id == buyer_id)) == 1


def test_declined_checkout_replay_preserves_state(shop, monkeypatch):
    app, actors, charges = setup(shop, monkeypatch)
    product = make_product(actors, stock=2)
    code, coupon_id = make_coupon(actors)
    data = dict(cart(product, coupon_code=code), card_label="TEST-DECLINE")
    buyer = actors["buyer"]
    decline = mutate(buyer, "POST", "/api/checkout", data)
    assert decline.status_code == 201
    order = decline.json["order"]
    assert order["status"] == "FAILED"
    replay = mutate(buyer, "POST", "/api/checkout", data)
    assert replay.status_code == 200 and replay.json == dict(order=order, replayed=True)
    conflict = mutate(buyer, "POST", "/api/checkout", dict(data, card_label="TEST-APPROVE"))
    assert conflict.status_code == 409
    assert len(charges) == 1
    with app.app_context():
        assert db.session.get(Product, product).stock == 2
        assert db.session.get(Coupon, coupon_id).used_count == 0
        assert db.session.get(Payment, order["id"]).outcome == "DECLINED"
        assert db.session.scalar(select(func.count()).select_from(Order).where(
            Order.buyer_id == buyer[2])) == 1


def test_checkout_key_is_scoped_to_buyer(shop, monkeypatch):
    app, actors, charges = setup(shop, monkeypatch)
    product = make_product(actors, stock=3)
    data = cart(product)
    buyer, other = actors["buyer"], actors["other"]
    results = [mutate(actor, "POST", "/api/checkout", data) for actor in (buyer, other)]
    assert [result.status_code for result in results] == [201, 201]
    orders = [result.json["order"]["id"] for result in results]
    assert orders[0] != orders[1]
    assert len({charge["idempotency_key"] for charge in charges}) == 2
    assert other[0].get(f"/api/buyer/orders/{orders[0]}").status_code == 403
    with app.app_context():
        assert db.session.get(Product, product).stock == 1
        assert db.session.get(Payment, orders[0]).charge_id != db.session.get(Payment, orders[1]).charge_id


@pytest.mark.parametrize("extra", [
    {"currency": "USD"},
    {"charge_id": "fixture"},
    {"amount_cents": 101},
    {"status": "PAID"},
    {"discount_cents": 0},
])
def test_checkout_rejects_fields_outside_client_contract(shop, monkeypatch, extra):
    _, actors, charges = setup(shop, monkeypatch)
    product = make_product(actors)
    result = mutate(actors["buyer"], "POST", "/api/checkout", dict(cart(product), **extra))
    assert result.status_code == 400
    assert result.json["error"] == "Invalid request fields"
    assert not charges


def test_unsigned_gateway_envelope_fails_closed_and_is_logged(shop, monkeypatch, caplog):
    app, actors, _ = setup(shop, monkeypatch)
    from app.routes import checkout
    simulator = checkout.gateway_transport

    def unsigned_response(payload, signed):
        return {"result": simulator(payload, signed)["result"]}

    monkeypatch.setattr(checkout, "gateway_transport", unsigned_response)
    product = make_product(actors, stock=2)
    coupon, coupon_id = make_coupon(actors)
    buyer = actors["buyer"]
    caplog.clear()
    with caplog.at_level("INFO", logger=app.logger.name):
        result = mutate(buyer, "POST", "/api/checkout", cart(product, coupon_code=coupon))
    assert result.status_code == 502 and result.json["error"] == "Payment verification failed"
    events = [json.loads(record.message) for record in caplog.records if record.message.startswith("{")]
    event, = [event for event in events if event["action"] == "verify_response"]
    assert event["event"] == "payment" and event["decision"] == "deny"
    assert event["policy"] == "gateway_integrity" and event["actor_id"] == buyer[2]
    assert event["request_id"]
    with app.app_context():
        assert db.session.get(Product, product).stock == 2
        assert db.session.get(Coupon, coupon_id).used_count == 0
        assert db.session.scalar(select(func.count()).select_from(Order).where(
            Order.buyer_id == buyer[2])) == 0
        assert db.session.scalar(select(func.count()).select_from(CheckoutRequest).where(
            CheckoutRequest.buyer_id == buyer[2])) == 0


def test_payment_charge_identifier_cannot_be_attached_twice(shop, monkeypatch, caplog):
    app, actors, _ = setup(shop, monkeypatch)
    from app.routes import checkout
    charge_id = uuid.uuid4()
    monkeypatch.setattr(checkout, "verified_charge", lambda _: (charge_id, "APPROVED"))
    first = make_product(actors, stock=2)
    second = make_product(actors, stock=2)
    original = mutate(actors["buyer"], "POST", "/api/checkout", cart(first))
    assert original.status_code == 201
    caplog.clear()
    with caplog.at_level("INFO", logger=app.logger.name):
        repeated = mutate(actors["other"], "POST", "/api/checkout", cart(second))
    assert repeated.status_code == 409 and repeated.json["error"] == "Charge already attached"
    events = [json.loads(record.message) for record in caplog.records if record.message.startswith("{")]
    event, = [event for event in events if event["action"] == "charge_reuse"]
    assert event["decision"] == "deny" and event["policy"] == "unique_charge"
    with app.app_context():
        assert db.session.get(Product, first).stock == 1
        assert db.session.get(Product, second).stock == 2
        assert db.session.scalar(select(func.count()).select_from(Payment).where(
            Payment.charge_id == charge_id)) == 1
