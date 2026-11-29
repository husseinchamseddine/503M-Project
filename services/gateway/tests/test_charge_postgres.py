import os
import uuid
from concurrent.futures import ThreadPoolExecutor
import pytest
from app import create_app, db
from app.models import Charge
from app.payment_protocol import signature, valid_signature
from sqlalchemy import select

KEY='gateway-test-key-'+'a'*40


def test_charge():
    url=os.getenv('TEST_DATABASE_URL')
    if not url: pytest.skip('TEST_DATABASE_URL not set')
    assert url.rsplit('/',1)[-1].startswith('test_')
    app=create_app({'TESTING':True,'SQLALCHEMY_DATABASE_URI':url,'PAYMENT_SIGNING_KEY':KEY})
    payload=dict(idempotency_key=str(uuid.uuid4()),card_label='TEST-APPROVE',amount_cents=101,currency='USD')
    def send(data):
        return app.test_client().post('/charge',json=data,headers={'X-Payment-Signature':signature(KEY,'charge-request-v1',data)})
    assert app.test_client().post('/charge',json=payload).status_code==403
    with ThreadPoolExecutor(max_workers=2) as pool: responses=list(pool.map(send,[payload,payload]))
    assert all(r.status_code==200 for r in responses)
    assert responses[0].json==responses[1].json
    result=responses[0].json
    assert valid_signature(KEY,'charge-response-v1',result['result'],result['signature'])
    assert result['result']['outcome']=='APPROVED'
    assert send(dict(payload,amount_cents=102)).status_code==409
    assert send(dict(payload,amount_cents=-1)).status_code==400
    assert send(dict(payload,idempotency_key=str(uuid.uuid4()),card_label='TEST-DECLINE')).json['result']['outcome']=='DECLINED'
    with app.app_context(): assert len(db.session.scalars(select(Charge).where(Charge.idempotency_key==uuid.UUID(payload['idempotency_key']))).all())==1
