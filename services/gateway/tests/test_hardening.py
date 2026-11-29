import uuid
from app import create_app
from app.payment_protocol import signature, valid_signature

KEY = 'a'*64


def test_unsigned_malformed_gateway_requests():
    client = create_app({'TESTING':True,'PAYMENT_SIGNING_KEY':KEY}).test_client()
    payload = dict(idempotency_key=str(uuid.uuid4()),card_label='TEST-APPROVE',amount_cents=100,currency='USD')
    for invalid in ('é'*64, 'g'*64, '0'*63):
        response=client.post('/charge',json=payload,headers={'X-Payment-Signature':invalid})
        assert response.status_code==403
    assert client.post('/charge',data=b'{"amount_cents":1,"amount_cents":2}',content_type='application/json').status_code==400
    assert client.get('/health').headers['Cache-Control']=='no-store'
    signed=signature(KEY,'charge-request-v1',payload)
    assert valid_signature(KEY,'charge-request-v1',payload,signed)
    assert not valid_signature(KEY,'charge-response-v1',payload,signed)
