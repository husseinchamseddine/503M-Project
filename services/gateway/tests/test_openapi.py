import json
from pathlib import Path
from app import create_app


def test_gateway_openapi_matches_routes():
    app = create_app({'TESTING':True})
    spec = json.loads((Path(app.root_path)/'openapi.json').read_text())
    actual={(rule.rule, method.lower()) for rule in app.url_map.iter_rules() for method in rule.methods-{'HEAD','OPTIONS'}}
    declared={(path, method) for path, methods in spec['paths'].items() for method in methods}
    assert actual == declared
    assert spec['paths']['/charge']['post']['security'] == [{'paymentSignature':[]}]
