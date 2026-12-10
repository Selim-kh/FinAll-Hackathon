import os
import re
import tempfile

os.environ["SMS_MODE"] = "demo"  # tests must NEVER send real SMS

_db = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db}"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Material, User  # noqa: E402
from app.security import hash_secret  # noqa: E402

HX = {"HX-Request": "true"}


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.add(Material(code="plastic", name_darija="Plastique", name_fr="Plastique", eco_points_per_kg=10))
        db.add(User(role="collector", full_name="Ahmed Test", phone="22111111", pin_hash=hash_secret("1234"),
                    referral_code="BR0001"))
        db.commit()
    with TestClient(app) as c:
        yield c


def csrf(c: TestClient) -> dict:
    html = c.get("/auth/login").text
    token = re.search(r'"X-CSRF-Token": "([^"]+)"', html).group(1)
    return {**HX, "X-CSRF-Token": token}


def test_pages_render(client):
    for url in ("/", "/services", "/tartib", "/auth/login", "/auth/register", "/auth/register?role=point"):
        assert client.get(url).status_code == 200, url


def test_dashboard_requires_login(client):
    r = client.get("/c", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/auth/login"


def test_login_ok_and_wrong_pin(client):
    h = csrf(client)
    r = client.post("/auth/login", data={"role": "collector", "identifier": "22 111 111", "pin": "0000"}, headers=h)
    assert "ghalet" in r.text
    r = client.post("/auth/login", data={"role": "collector", "identifier": "22111111", "pin": "1234"}, headers=h)
    assert r.headers.get("HX-Redirect") == "/c"
    assert "Aslema Ahmed" in client.get("/c").text


def test_lock_after_5_failures(client):
    h = csrf(client)
    for _ in range(5):
        client.post("/auth/login", data={"role": "collector", "identifier": "22111111", "pin": "9999"}, headers=h)
    r = client.post("/auth/login", data={"role": "collector", "identifier": "22111111", "pin": "1234"}, headers=h)
    assert "msakker" in r.text


def test_csrf_required(client):
    r = client.post("/auth/login", data={"role": "collector", "identifier": "22111111", "pin": "1234"}, headers=HX)
    assert r.status_code == 403


def test_register_collector_full_flow(client):
    h = csrf(client)
    r = client.post("/auth/register", headers=h, data={
        "role": "collector", "full_name": "Sami Ben Ali", "phone": "22 222 222", "birth_date": "1995-01-01",
        "governorate": "Tunis", "referral_code": "br0001", "heard_from": "point",
        "collector_profile": "main", "main_goal": "equipment"})
    otp = re.search(r"tracking-\[\.3em\] ml-1\">(\d{6})<", r.text).group(1)
    assert "wrong" not in r.text
    r = client.post("/auth/otp/verify", headers=h, data={"otp": "000000" if otp != "000000" else "111111"})
    assert "mouch s7i7" in r.text
    r = client.post("/auth/otp/verify", headers=h, data={"otp": otp})
    assert 'name="pin_confirm"' in r.text
    r = client.post("/auth/register/pin", headers=h, data={"pin": "5678", "pin_confirm": "5679"})
    assert "kifkif" in r.text
    r = client.post("/auth/register/pin", headers=h, data={"pin": "5678", "pin_confirm": "5678"})
    assert r.headers.get("HX-Redirect") == "/c"
    with SessionLocal() as db:
        sami = db.query(User).filter(User.phone == "22222222").one()
        assert sami.wallet is not None and sami.active_card is not None
        assert sami.referred_by_id is not None
    page = client.get("/c").text
    assert "Mabrouk" in page and "Aslema Sami" in page
    assert "0.00" in page and "0 no9ta" in page and re.search(r">0 <span[^>]*>kg<", page)


def test_register_refuses_minor(client):
    h = csrf(client)
    r = client.post("/auth/register", headers=h, data={
        "role": "collector", "full_name": "Petit Test", "phone": "22333333", "birth_date": "2012-01-01",
        "governorate": "Tunis"})
    assert "18 sna" in r.text


def test_register_point_is_pending(client):
    h = csrf(client)
    r = client.post("/auth/register", headers=h, data={
        "role": "point", "business_name": "Point Test", "full_name": "Fatma Test", "phone": "71999999",
        "governorate": "Sfax", "price_plastic": "abc", "price_metal": "2", "price_cardboard": "0.15",
        "price_glass": "0.1"})
    assert "0,001" in r.text  # a price that is not a number is refused, with a clear message
    r = client.post("/auth/register", headers=h, data={
        "role": "point", "business_name": "Point Test", "full_name": "Fatma Test", "phone": "71999999",
        "governorate": "Sfax", "price_plastic": "0,700", "price_metal": "2", "price_cardboard": "0.15",
        "price_glass": "0.1"})
    otp = re.search(r"tracking-\[\.3em\] ml-1\">(\d{6})<", r.text).group(1)
    client.post("/auth/otp/verify", headers=h, data={"otp": otp})
    r = client.post("/auth/register/pin", headers=h, data={"pin": "1357", "pin_confirm": "1357"})
    assert r.headers.get("HX-Redirect") == "/p"
    assert "En attente de vérification" in client.get("/p").text
    from app.models import CollectionPoint, PointPrice
    with SessionLocal() as db:
        pt = db.query(CollectionPoint).filter(CollectionPoint.name == "Point Test").one()
        plastic = db.query(Material).filter(Material.code == "plastic").one()
        pp = db.query(PointPrice).filter(PointPrice.point_id == pt.id, PointPrice.material_id == plastic.id).one()
        assert pp.price_millimes_per_kg == 700  # the price the agent typed at signup


def test_otp_status_and_resend_cooldown(client):
    h = csrf(client)
    r = client.post("/auth/register", headers=h, data={
        "role": "collector", "full_name": "Rim Test", "phone": "22444444", "birth_date": "1990-01-01",
        "governorate": "Tunis", "heard_from": "social", "collector_profile": "extra", "main_goal": "health"})
    first = re.search(r"tracking-\[\.3em\] ml-1\">(\d{6})<", r.text).group(1)
    assert "Ab3ath marra okhra" in r.text
    assert first in client.get("/auth/otp/status", headers=HX).text
    # too early: same code, no new SMS
    r = client.post("/auth/otp/resend", headers=h)
    assert first in r.text


def test_old_code_still_works_after_resend(client, monkeypatch):
    """Phone Link can deliver the 1st SMS late: after « Ab3ath marra okhra » both codes must work."""
    from app.services import sms
    monkeypatch.setattr(sms, "RESEND_AFTER_SECONDS", 0)
    h = csrf(client)
    r = client.post("/auth/register", headers=h, data={
        "role": "collector", "full_name": "Late Sms", "phone": "22555555", "birth_date": "1990-01-01",
        "governorate": "Tunis", "heard_from": "social", "collector_profile": "main", "main_goal": "family"})
    first = re.search(r"tracking-\[\.3em\] ml-1\">(\d{6})<", r.text).group(1)
    r = client.post("/auth/otp/resend", headers=h)
    second = re.search(r"tracking-\[\.3em\] ml-1\">(\d{6})<", r.text).group(1)
    r = client.post("/auth/otp/verify", headers=h, data={"otp": f" {first[:3]} {first[3:]} "})  # spaces are ignored
    assert "pin" in r.text.lower() and "mouch s7i7" not in r.text
