import os
import logging
from werkzeug.exceptions import HTTPException
from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy

from .models import Base
from .json_input import StrictJSONProvider

db = SQLAlchemy(model_class=Base)


def create_app(test_config=None):
    app = Flask(__name__, static_folder=None)
    app.json = StrictJSONProvider(app)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///:memory:"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SECRET_KEY=os.getenv("SECRET_KEY"),
        PAYMENT_SIGNING_KEY=os.getenv("PAYMENT_SIGNING_KEY"),
        MAX_CONTENT_LENGTH=16384,
    )
    if test_config:
        app.config.update(test_config)
    db.init_app(app)

    @app.get("/health")
    def health():
        return jsonify(service="payment-gateway", status="ok")

    from .charge import bp
    app.register_blueprint(bp)
    app.logger.setLevel(logging.INFO)

    @app.errorhandler(HTTPException)
    def http_error(error):
        if error.code >= 400 and error.code < 500:
            app.logger.info("gateway request rejected status=%s", error.code)
        return {"error": error.description}, error.code

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return {"error": "Internal server error"}, 500
    @app.after_request
    def security_headers(response):
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    return app
