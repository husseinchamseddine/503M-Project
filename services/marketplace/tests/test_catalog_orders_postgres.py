"""Endpoint-level checks using a disposable migrated PostgreSQL database."""
import json
import os
import uuid
import pytest
from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import User, SellerProfile, Product, CheckoutRequest, Order, OrderItem, Payment

PW = 'CatalogTestPassword123!'

@pytest.fixture
def shop():
    url = os.getenv('TEST_DATABASE_URL')
    if not url:
        pytest.skip('TEST_DATABASE_URL not set')
    assert url.rsplit('/', 1)[-1].startswith('test_')
    app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': url, 'SECRET_KEY': 'catalog-test-key-only'})
    ids = {}
    suffix = uuid.uuid4().hex[:12]
    with app.app_context():
        for name, kind, verification in [('buyer','BUYER',None), ('other','BUYER',None), ('seller','BUYER','VERIFIED'), ('draft','BUYER','UNVERIFIED'), ('finance','FINANCE',None)]:
            email = f'{name}-{suffix}@example.test'
            user = User(full_name=name, email=email, phone='123', account_type=kind, password_hash=generate_password_hash(PW))
            db.session.add(user)
            db.session.flush()
            ids[name] = (user.id, email)
            if verification:
                db.session.add(SellerProfile(user_id=user.id, store_name=name, verification_status=verification))
        db.session.commit()
    clients = {}
    for name, (uid, email) in ids.items():
        c = app.test_client()
        # Distinct simulated source per test fixture avoids cross-test IP buckets.
        c.environ_base['REMOTE_ADDR'] = '10.' + '.'.join(str(int(suffix[i:i+2],16)) for i in (0,2,4))
        r = c.post('/api/auth/login', json={'email':email, 'password':PW})
        assert r.status_code == 200
        clients[name] = (c, {'X-CSRF-Token': r.json['csrf_token']}, uid)
    return app, clients


def product_data(**extra):
    return {'name':'Test camera', 'description':'A camera', 'price_cents':1250, 'stock':2, **extra}


def mutate(actor, method, path, data):
    c, headers, _ = actor
    return c.open(path, method=method, json=data, headers=headers)


def test_catalog_permissions(shop):
    app, a = shop
    path = '/api/seller/products'
    visitor = app.test_client()
    assert mutate(a['buyer'],'POST',path,product_data()).status_code == 403
    assert mutate(a['finance'],'POST',path,product_data()).status_code == 403
    assert mutate(a['draft'],'POST',path,product_data(status='PUBLISHED')).status_code == 403
    r = mutate(a['draft'],'POST',path,product_data())
    assert r.status_code == 201
    draft = r.json['product']['id']
    assert visitor.get(f'/api/products/{draft}').status_code == 404
    assert a['draft'][0].get(f'{path}/{draft}').status_code == 200
    assert a['seller'][0].get(f'{path}/{draft}').status_code == 403
    assert mutate(a['draft'],'PATCH',f'{path}/{draft}',{'status':'PUBLISHED'}).status_code == 403
    assert mutate(a['seller'],'PATCH',f'{path}/{draft}',{'stock':99}).status_code == 403
    assert mutate(a['seller'],'DELETE',f'{path}/{draft}',{}).status_code == 403
    assert mutate(a['seller'],'POST',path,product_data(seller_id=a['draft'][2])).status_code == 400
    for bad in (-1, 1.5, True, '10'):
        assert mutate(a['seller'],'POST',path,product_data(stock=bad)).status_code == 400
    assert mutate(a['seller'],'POST',path,product_data(price_cents=-1)).status_code == 400
    assert a['seller'][0].post(path,json=product_data()).status_code == 403
    r = mutate(a['seller'],'POST',path,product_data(name='Unique public camera 503',status='PUBLISHED'))
    assert r.status_code == 201
    pid = r.json['product']['id']
    assert visitor.get(f'/api/products/{pid}').status_code == 200
    results = visitor.get('/api/products?q=Unique+public+camera+503').json['products']
    assert pid in {p['id'] for p in results}
    assert draft not in {p['id'] for p in visitor.get('/api/products').json['products']}
    assert draft not in {p['id'] for p in a['seller'][0].get(path).json['products']}
    assert mutate(a['seller'],'PATCH',f'{path}/{pid}',{'price_cents':2200}).json['product']['price_cents'] == 2200
    assert mutate(a['seller'],'PATCH',f'{path}/{pid}',{'status':'DRAFT'}).status_code == 200
    assert visitor.get(f'/api/products/{pid}').status_code == 404
    assert mutate(a['seller'],'DELETE',f'{path}/{pid}',{}).status_code == 200


def test_order_ownership_and_transitions(shop):
    app, a = shop
    buyer, seller = a['buyer'][2], a['seller'][2]
    orders = {}
    # Test fixtures only. Production has no endpoint to create Paid orders directly.
    with app.app_context():
        p = Product(seller_id=seller, name='Order fixture', description='test', price_cents=1250, stock=5, status='PUBLISHED')
        db.session.add(p); db.session.flush()
        pid = p.id
        for status, outcome in [('PAID','APPROVED'), ('FAILED','DECLINED')]:
            c = CheckoutRequest(buyer_id=buyer, idempotency_key=uuid.uuid4().hex, request_hash='a'*64, gateway_key=uuid.uuid4())
            db.session.add(c); db.session.flush()
            o = Order(checkout_request_id=c.id, buyer_id=buyer, seller_id=seller, shipping_address='Test address', subtotal_cents=1250, discount_cents=0, total_cents=1250, currency='USD', status=status, payment_outcome=outcome)
            db.session.add(o); db.session.flush()
            db.session.add_all([OrderItem(order_id=o.id, product_id=pid, seller_id=seller, product_name=p.name, unit_price_cents=1250, quantity=1), Payment(order_id=o.id, charge_id=uuid.uuid4(), amount_cents=1250, currency='USD', outcome=outcome)])
            orders[status] = o.id
        db.session.commit()
    oid, failed = orders['PAID'], orders['FAILED']
    bp, sp = f'/api/buyer/orders/{oid}', f'/api/seller/orders/{oid}'
    assert a['buyer'][0].get(bp).json['order']['items'][0]['unit_price_cents'] == 1250
    assert a['seller'][0].get(sp).status_code == 200
    assert a['other'][0].get(bp).status_code == 403
    assert a['draft'][0].get(sp).status_code == 403
    assert a['finance'][0].get(bp).status_code == 403
    assert oid in {o['id'] for o in a['buyer'][0].get('/api/buyer/orders').json['orders']}
    assert oid not in {o['id'] for o in a['other'][0].get('/api/buyer/orders').json['orders']}
    assert oid in {o['id'] for o in a['seller'][0].get('/api/seller/orders').json['orders']}
    assert oid not in {o['id'] for o in a['draft'][0].get('/api/seller/orders').json['orders']}
    assert mutate(a['buyer'],'POST',bp+'/deliver',{}).status_code == 403
    assert mutate(a['draft'],'POST',sp+'/ship',{'tracking_number':'TRACK'}).status_code == 403
    assert mutate(a['seller'],'POST',f'/api/seller/orders/{failed}/ship',{'tracking_number':'TRACK'}).status_code == 403
    assert mutate(a['seller'],'POST',sp+'/ship',{'tracking_number':' '}).status_code == 400
    assert mutate(a['seller'],'POST',sp+'/ship',{'tracking_number':'TRACK','status':'DELIVERED'}).status_code == 400
    assert mutate(a['seller'],'POST',sp+'/ship',{'tracking_number':'TRACK'}).json['order']['status'] == 'SHIPPED'
    assert mutate(a['seller'],'POST',sp+'/ship',{'tracking_number':'TRACK2'}).status_code == 403
    assert mutate(a['other'],'POST',bp+'/deliver',{}).status_code == 403
    assert mutate(a['buyer'],'POST',bp+'/deliver',{}).json['order']['status'] == 'DELIVERED'
    assert mutate(a['buyer'],'POST',bp+'/deliver',{}).status_code == 403
    assert mutate(a['seller'],'DELETE',f'/api/seller/products/{pid}',{}).status_code == 409

@pytest.mark.parametrize("path,method,data,kind,target,policy", [
    ("/api/seller/products/{id}", "GET", None, "product", "product", "P1"),
    ("/api/admin/sellers/{id}/verify", "POST", {}, "user", "draft", "RBAC"),
    ("/api/seller/orders/{id}/ship", "POST", {}, "order", "order", "resource_unavailable"),
])
def test_authorization_audit_identifies_target(shop, caplog, path, method, data, kind, target, policy):
    app, actors = shop
    actor = actors["buyer"] if target == "draft" else actors["seller"]
    ids = {"draft": actors["draft"][2], "order": 2**63 - 1}
    if target == "product":
        product = mutate(actors["draft"], "POST", "/api/seller/products", product_data())
        ids["product"] = product.json["product"]["id"]
    url = path.format(id=ids[target])
    caplog.clear()
    with caplog.at_level("INFO", logger=app.logger.name):
        response = actor[0].open(url, method=method, json=data, headers=actor[1])
    assert response.status_code == (404 if policy == "resource_unavailable" else 403)
    event, = [event for entry in caplog.records if entry.message.startswith("{")
              and (event := json.loads(entry.message))["event"] == "authorization"]
    assert event["decision"] == "deny" and event["policy"] == policy
    assert event["actor_id"] == actor[2]
    assert event["resource_type"] == kind and event["resource"] == str(ids[target])
    assert all(event[key] for key in ("action", "reason", "request_id", "time"))
    assert actor[1]["X-CSRF-Token"] not in caplog.text
