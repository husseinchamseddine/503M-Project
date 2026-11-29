"""Locally hosted Swagger UI. No third-party runtime scripts or secret persistence."""
from pathlib import Path
from flask import Blueprint, Response, abort, send_from_directory
from ..security.auth import protected

bp = Blueprint('docs', __name__, url_prefix='/api')

@bp.get('/docs')
@protected('api_docs')
def index():
    return Response('''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Marketplace API</title><link rel="stylesheet" href="/api/docs/assets/swagger-ui.css"></head><body><div id="swagger-ui"></div><script src="/api/docs/assets/swagger-ui-bundle.js"></script><script src="/api/docs/assets/swagger-ui-standalone-preset.js"></script><script src="/api/docs/init.js"></script></body></html>''', mimetype='text/html', headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})

@bp.get('/docs/assets/<filename>')
@protected('api_docs')
def asset(filename):
    if filename not in {'swagger-ui.css','swagger-ui-bundle.js','swagger-ui-standalone-preset.js'}:
        abort(404)
    return send_from_directory("/opt/swagger-ui", filename)

@bp.get('/docs/init.js')
@protected('api_docs')
def init():
    return send_from_directory(Path(__file__).resolve().parent.parent, 'swagger-init.js', max_age=0)

@bp.get('/openapi.json')
@protected('api_docs')
def spec():
    return send_from_directory(Path(__file__).resolve().parent.parent, 'openapi.json', max_age=0)
