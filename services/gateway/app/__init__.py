import os
from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy

from .models import Base

db = SQLAlchemy(model_class=Base)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///:memory:"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SECRET_KEY=os.getenv("SECRET_KEY"),
    )
    if test_config:
        app.config.update(test_config)
    db.init_app(app)

    @app.get("/health")
    def health():
        return jsonify(service="payment-gateway", status="ok")

    # TODO: implement the one required authenticated Charge endpoint.
    # It must accept idempotency key, test card label, amount and currency;
    # respond with signed Approved/Declined result and unique charge ID.
    return app
