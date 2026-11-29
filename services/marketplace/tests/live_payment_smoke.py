"""Explicitly invoked integration smoke: real gateway HTTP, disposable databases only."""
import os
from datetime import timedelta
import uuid
from urllib.request import urlopen
from app import create_app, db
from app.models import User, SellerProfile, Product, Coupon, Payment
from app.security.auth import now
from werkzeug.security import generate_password_hash


def main():
    url = os.environ['TEST_DATABASE_URL']
    target = os.environ['PAYMENT_GATEWAY_URL']
    assert url.rsplit('/',1)[-1].startswith('test_e2e_')
    assert target.startswith('http://test-e2e-gateway-') and target.endswith(':5001')
    assert urlopen(target+'/health', timeout=5).status == 200
    app = create_app({'TESTING':True,'SQLALCHEMY_DATABASE_URI':url, 'SECRET_KEY':'isolated-smoke-test-session-key', 'COOKIE_SECURE':False})
    password = 'Synthetic-Smoke-Password!'
    actors = {}
    with app.app_context():
        for name,kind in [('buyer','BUYER'),('other','BUYER'),('seller','BUYER'),('finance','FINANCE'),('admin','ADMIN')]:
            u=User(email=f'{name}@example.test',full_name=name,phone='123',account_type=kind,password_hash=generate_password_hash(password),must_change_credentials=False)
            db.session.add(u); db.session.flush()
            if name=='seller': db.session.add(SellerProfile(user_id=u.id,store_name='Smoke shop',verification_status='VERIFIED'))
        db.session.commit()
    for name in ['buyer','other','seller','finance','admin']:
        c=app.test_client(); r=c.post('/api/auth/login',json={'email':f'{name}@example.test','password':password})
        assert r.status_code==200, r.status_code
        actors[name]=(c,{'X-CSRF-Token':r.json['csrf_token']})
    def call(name, method, path, body=None, status=200):
        c,h=actors[name]; r=c.open(path,method=method,json=body,headers=h)
        assert r.status_code==status, (name,path,r.status_code,r.json)
        return r.json
    p=call('seller','POST','/api/seller/products',{'name':'Smoke product','description':'Synthetic','price_cents':101,'stock':2,'status':'PUBLISHED'},201)['product']['id']
    coupon=call('finance','POST','/api/finance/coupons',{'code':'SMOKE50','discount_type':'PERCENT','percentage':'50','valid_from':(now()-timedelta(days=1)).isoformat(),'valid_until':(now()+timedelta(days=1)).isoformat(),'max_uses':1},201)['coupon']['id']
    data={'items':[{'product_id':p,'quantity':1}],'shipping_address':'Synthetic address','coupon_code':'SMOKE50','card_label':'TEST-DECLINE','idempotency_key':uuid.uuid4().hex}
    assert call('buyer','POST','/api/coupons/validate',{'items':data['items'],'coupon_code':'SMOKE50'})['total_cents']==50
    decline=call('buyer','POST','/api/checkout',data,201)['order']; assert decline['status']=='FAILED'
    with app.app_context():
        assert db.session.get(Product,p).stock==2 and db.session.get(Coupon,coupon).used_count==0
    print('PASS real gateway decline: stock/coupon unchanged',flush=True)
    data.update(card_label='TEST-APPROVE',idempotency_key=uuid.uuid4().hex)
    paid=call('buyer','POST','/api/checkout',data,201)['order']; oid=paid['id']
    assert paid['status']=='PAID' and paid['total_cents']==50 and paid['discount_cents']==51
    replay=call('buyer','POST','/api/checkout',data); assert replay['replayed'] and replay['order']['id']==oid
    call('buyer','POST','/api/checkout',dict(data,shipping_address='Changed'),409)
    call('other','POST','/api/checkout',dict(data,idempotency_key=uuid.uuid4().hex),409)
    with app.app_context():
        assert db.session.get(Product,p).stock==1 and db.session.get(Coupon,coupon).used_count==1
        assert db.session.query(Payment).count()==2
    print('PASS real gateway approval, half-up rounding, replay and coupon limit',flush=True)
    call('other','GET',f'/api/buyer/orders/{oid}',status=403)
    call('buyer','POST',f'/api/buyer/orders/{oid}/deliver',{},403)
    assert call('seller','POST',f'/api/seller/orders/{oid}/ship',{'tracking_number':'SMOKE-TRACK'})['order']['status']=='SHIPPED'
    assert call('buyer','POST',f'/api/buyer/orders/{oid}/deliver',{})['order']['status']=='DELIVERED'
    call('buyer','POST',f'/api/buyer/orders/{oid}/deliver',{},403)
    assert len(call('finance','GET','/api/finance/payments')['payments'])==2
    call('admin','GET','/api/finance/payments',status=403)
    print('PASS ownership, order state transitions and Finance-only payments',flush=True)

if __name__=='__main__': main()
