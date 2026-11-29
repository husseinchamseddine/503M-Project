import os
import logging
from werkzeug.exceptions import HTTPException
from flask import Flask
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
        PAYMENT_GATEWAY_URL=os.getenv("PAYMENT_GATEWAY_URL", "http://gateway:5001"),
        COOKIE_SECURE=os.getenv("COOKIE_SECURE", "false").lower() == "true",
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    db.init_app(app)

    from .routes.health import bp as health_bp
    app.register_blueprint(health_bp)
    from .routes.accounts import bp as accounts_bp
    from .security.auth import enforce_request
    from .seed import seed_accounts, seed_products, seed_coupons
    from .routes.catalog import bp as catalog_bp
    from .routes.orders import bp as orders_bp
    app.register_blueprint(accounts_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(orders_bp)
    from .routes.checkout import bp as checkout_bp
    app.register_blueprint(checkout_bp)
    from .routes.docs import bp as docs_bp
    app.register_blueprint(docs_bp)
    app.before_request(enforce_request)
    app.cli.add_command(seed_accounts)
    app.cli.add_command(seed_products)
    app.cli.add_command(seed_coupons)
    app.logger.setLevel(logging.INFO)

    @app.errorhandler(HTTPException)
    def http_error(error):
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
