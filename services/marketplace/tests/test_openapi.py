import json
import re
from pathlib import Path
from app import create_app
from app.security.policy import decide


def test_documented_routes_and_security():
    app = create_app({'TESTING': True})
    client = app.test_client()
    response = client.get('/api/openapi.json')
    assert response.status_code == 200
    spec = response.json
    assert spec['openapi'] == '3.0.3'
    actual = set()
    for rule in app.url_map.iter_rules():
        path = re.sub(r'<(?:[^:>]+:)?([^>]+)>', r'{\1}', rule.rule)
        assert getattr(app.view_functions[rule.endpoint], 'security_action', None)
        actual.update((path, method.lower()) for method in rule.methods - {'HEAD','OPTIONS'})
    declared = {(path, method) for path, operations in spec['paths'].items() for method in operations}
    assert actual == declared
    assert client.get('/api/docs').status_code == 200
    assert client.get('/api/docs/init.js').status_code == 200
    assert client.get('/api/docs/assets/not-allowed.js').status_code == 404
    assert 'script-src \'self\'' in client.get('/api/docs').headers['Content-Security-Policy']
    assert client.post('/api/finance/coupons', json={}).status_code == 401
    assert client.get('/api/finance/payments').status_code == 401
    assert spec['paths']['/api/admin/credentials']['post']['security'] == [{'sessionCookie': [], 'csrfToken': []}]
    pending = {'roles':['ADMIN'], 'must_change_credentials':True}
    assert decide(subject=pending, action='api_docs')[0]
    assert not decide(subject=pending, action='verify_seller')[0]


def test_local_swagger_assets():
    import pytest
    if not Path('/opt/swagger-ui').is_dir():
        pytest.skip('Swagger distribution installed in Docker image')
    client = create_app({'TESTING': True}).test_client()
    for asset in ('swagger-ui.css','swagger-ui-bundle.js','swagger-ui-standalone-preset.js'):
        r=client.get('/api/docs/assets/'+asset)
        assert r.status_code==200
        assert len(r.data)>1000
