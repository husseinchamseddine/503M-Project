"""Business-rule tests; mocked transport signs responses, gateway tested separately."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import uuid
from app import db
from app.models import Product, Coupon, Payment
from app.payment_protocol import fingerprint, signature
from app.security.auth import now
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


def test_races(shop,monkeypatch):
    app,a,calls=setup(shop,monkeypatch)
    pid=make_product(a,stock=1)
    def compete(pair):
        actor,data=pair
        return mutate(actor,'POST','/api/checkout',data).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(compete,[(a['buyer'],cart(pid)),(a['other'],cart(pid))]))==[201,409]
    p1,p2=make_product(a,stock=1),make_product(a,stock=1)
    code,cid=make_coupon(a)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(compete,[(a['buyer'],cart(p1,coupon_code=code)),(a['other'],cart(p2,coupon_code=code))]))==[201,409]
    with app.app_context():
        assert db.session.get(Coupon,cid).used_count==1
        assert db.session.get(Product,p1).stock+db.session.get(Product,p2).stock==1
