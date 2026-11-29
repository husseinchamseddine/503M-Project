"""Regression checks for request validation and the centralized policy gate."""
import pytest
from app import create_app
from app.security.policy import decide
from app.payment_protocol import signature, valid_signature


@pytest.mark.parametrize('body', [
    b'{"email":"a@example.test","email":"b@example.test","password":"x"}',
    b'{"x":NaN}', b'{"x":1e999}', b'{"x":"\\ud800"}', b'{"x":"\\u0000"}',
])
def test_strict_json(body):
    app = create_app({'TESTING': True})
    with pytest.raises(ValueError):
        app.json.loads(body)


@pytest.mark.parametrize('rule', [
    {'roles':'BUYER','policies':[]},
    {'roles':['BUYER'],'policies':'P1'},
    {'roles':['BUYER','UNKNOWN'],'policies':[]},
    {'roles':['BUYER'],'policies':['UNKNOWN']},
    {'roles':['BUYER'],'policies':[], 'unexpected':True},
])
def test_malformed_rule_fails_closed(rule):
    assert decide(subject={'roles':['BUYER']}, action='x', matrix={'x':rule}) == (False,'fail_closed')


def test_security_headers_and_unmapped_route():
    client = create_app({'TESTING':True}).test_client()
    r = client.get('/api/health')
    assert r.status_code == 200
    assert r.headers['Cache-Control'] == 'no-store'
    assert r.headers['X-Content-Type-Options'] == 'nosniff'
    assert r.headers['X-Frame-Options'] == 'DENY'
    assert r.headers['Referrer-Policy'] == 'no-referrer'
    assert client.get('/api/not-a-route').status_code == 403
    assert client.get('/api/products/9223372036854775808').status_code == 404


def test_signature_header_format():
    key = 'a'*64; data = {'x':1}
    signed = signature(key,'test',data)
    assert valid_signature(key,'test',data,signed)
    for invalid in (None, '', 'é'*64, 'g'*64, signed.upper(), 'a'*65):
        assert not valid_signature(key,'test',data,invalid)
