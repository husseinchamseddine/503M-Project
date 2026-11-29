"""Tests operate only on the disposable database provided by test-auth.sh."""
from app import db
from app.security import auth
from app.routes import checkout
from app.models import Product
from test_catalog_orders_postgres import shop, mutate, product_data, PW
from test_checkout_postgres import cart, make_product


def test_csrf_before_cart_loader(shop, monkeypatch):
    app, a = shop
    calls = []
    def forbidden(*args, **kwargs):
        calls.append(args)
        raise AssertionError('forged request reached checkout rate limiter')
    monkeypatch.setattr(checkout, 'rate_limit', forbidden)
    client = a['buyer'][0]
    assert client.post('/api/checkout', json={}).status_code == 403
    assert client.post('/api/checkout', json={}, headers={'X-CSRF-Token':'é'*64}).status_code == 403
    assert client.post('/api/checkout', data='{}', content_type='text/plain').status_code == 415
    assert calls == []


def test_injection_and_mass_assignment(shop):
    app, a = shop
    visitor = app.test_client()
    pid = make_product(a, name='A literal 503 camera')
    assert visitor.get('/api/products', query_string={'q':"' OR 1=1 --"}).json['products'] == []
    assert visitor.get('/api/products', query_string={'q':'A literal 503 camera'}).status_code == 200
    assert mutate(a['seller'],'PATCH',f'/api/seller/products/{pid}',{'seller_id':a['other'][2]}).status_code == 400
    assert a['buyer'][0].get('/api/finance/payments').status_code == 403
    assert mutate(a['buyer'],'POST','/api/checkout',dict(cart(pid),payment_status='APPROVED')).status_code == 400
    with app.app_context():
        assert db.session.get(Product,pid).seller_id == a['seller'][2]


def test_password_rotation_revokes_copied_cookie(shop):
    app, a = shop
    buyer, headers, _ = a['buyer']
    stolen = app.test_client()
    stolen.set_cookie(auth.COOKIE, buyer.get_cookie(auth.COOKIE).value)
    response = buyer.post('/api/auth/password', json={'current_password':PW,'new_password':'FreshPassword123!'}, headers=headers)
    assert response.status_code == 200
    assert stolen.get('/api/auth/me').status_code == 401
    assert buyer.get('/api/auth/me').status_code == 200
    assert buyer.post('/api/seller/apply',json={'store_name':'Shop'},headers=headers).status_code == 403


def test_login_limit_and_invalid_json(shop, monkeypatch):
    app, a = shop
    client = app.test_client()
    client.environ_base['REMOTE_ADDR'] = '192.0.2.54'
    fixed = auth.now()
    monkeypatch.setattr(auth, 'now', lambda: fixed)
    # Account is deliberately absent; use unique email to avoid earlier rate buckets.
    import uuid
    email = f'{uuid.uuid4().hex}@example.test'
    malformed = client.post('/api/auth/login', data=b'{"email":"a","email":"b","password":"x"}',content_type='application/json')
    assert malformed.status_code == 400
    for i in range(8):
        assert client.post('/api/auth/login',json={'email':email,'password':'wrong-password'}).status_code == 401
    assert client.post('/api/auth/login',json={'email':email,'password':'wrong-password'}).status_code == 429
