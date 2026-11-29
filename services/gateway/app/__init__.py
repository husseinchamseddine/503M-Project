import os
from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy

from .models import Base

db = SQLAlchemy(model_class=Base)


def create_app(test_config=None):
    app = Flask(__name__, static_folder=None)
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
    return app
