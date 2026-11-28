from app import create_app


def test_gateway_health():
    app = create_app({"TESTING": True})
    response = app.test_client().get("/health")
    assert response.status_code == 200
    assert response.json == {"service": "payment-gateway", "status": "ok"}
