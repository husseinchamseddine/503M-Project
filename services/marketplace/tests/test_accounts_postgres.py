"""Integration tests must run against a disposable migrated PostgreSQL database."""
import os
import pytest
from app import create_app, db
from app.models import User, SellerProfile
from werkzeug.security import generate_password_hash

@pytest.fixture
def app():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    assert url.rsplit('/', 1)[-1].startswith('test_'), "Use disposable test database only"
    app = create_app({"TESTING":True,"SQLALCHEMY_DATABASE_URI":url,"SECRET_KEY":"integration-test-only-key"})
    with app.app_context():
        admin = User(full_name="Admin",email="admin@example.test",phone="123",account_type="ADMIN",
                     password_hash=generate_password_hash("InitialAdminPassword!"),must_change_credentials=True)
        db.session.add(admin)
        db.session.commit()
    yield app


def post(client,path,data,csrf=None):
    return client.post(path,json=data,headers={"X-CSRF-Token":csrf} if csrf else {})


def login(client,email,password):
    return post(client,"/api/auth/login",{"email":email,"password":password})


def test_account_lifecycle(app):
    buyer, admin, stolen = app.test_client(),app.test_client(),app.test_client()
    pw="BuyerPassword123!"
    data={"full_name":"Buyer","email":"buyer@example.test","phone":"123","password":pw}
    assert post(buyer,"/api/auth/register",{**data,"account_type":"ADMIN"}).status_code==400
    assert post(buyer,"/api/auth/register",data).status_code==201
    assert login(buyer,data["email"],"incorrect").status_code==401
    response=login(buyer,data["email"],pw)
    assert response.status_code==200
    csrf=response.json["csrf_token"]
    uid=response.json["user"]["id"]
    assert post(buyer,"/api/seller/apply",{"store_name":"Shop"}).status_code==403
    assert post(buyer,"/api/seller/apply",{"store_name":"Shop"},csrf).status_code==201
    assert buyer.get("/api/auth/me").json["user"]["roles"]==["BUYER","SELLER"]
    assert not buyer.get("/api/auth/me").json["user"]["verified"]
    assert post(buyer,f"/api/admin/sellers/{uid}/verify",{},csrf).status_code==403
    a=login(admin,"admin@example.test","InitialAdminPassword!").json["csrf_token"]
    assert post(admin,f"/api/admin/sellers/{uid}/verify",{},a).status_code==403
    r=post(admin,"/api/admin/credentials",{"current_password":"InitialAdminPassword!","new_email":"newadmin@example.test","new_password":"NewAdminPassword123!"},a)
    assert r.status_code==200
    a=r.json["csrf_token"]
    assert post(admin,f"/api/admin/sellers/{uid}/verify",{},a).status_code==200
    assert buyer.get("/api/auth/me").json["user"]["verified"]
    stolen.set_cookie("marketplace_sid",buyer.get_cookie("marketplace_sid").value)
    assert post(admin,f"/api/admin/users/{uid}/suspend",{},a).status_code==200
    assert buyer.get("/api/auth/me").status_code==401
    assert stolen.get("/api/auth/me").status_code==401
    assert login(app.test_client(),data["email"],pw).status_code==401
    assert post(admin,f"/api/admin/users/{uid}/reactivate",{},a).status_code==200
    assert stolen.get("/api/auth/me").status_code==401
    b=app.test_client(); r=login(b,data["email"],pw); assert r.status_code==200
    csrf=r.json["csrf_token"]
    assert post(b,"/api/auth/logout",{},csrf).status_code==200
    assert b.get("/api/auth/me").status_code==401
