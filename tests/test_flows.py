"""End-to-end flows on the demo seed: every screen of every role + POS sale + TrustAI + partner decision."""
import os
import re
import tempfile

os.environ["SMS_MODE"] = "demo"  # tests must NEVER send real SMS

os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(tempfile.mkdtemp(), 'flows.db')}")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import FraudAlert, Material, Sale, User, Wallet  # noqa: E402
from scripts import seed  # noqa: E402

HX = {"HX-Request": "true"}


@pytest.fixture()
def client():
    seed.main()
    with TestClient(app) as c:
        yield c


def token(c: TestClient, url: str = "/auth/login") -> str:
    return re.search(r'"X-CSRF-Token": "([^"]+)"', c.get(url).text).group(1)


def login(c: TestClient, role: str, **data) -> dict:
    h = {**HX, "X-CSRF-Token": token(c)}
    r = c.post("/auth/login", data={"role": role, **data}, headers=h)
    assert r.headers.get("HX-Redirect"), r.text[:300]
    return h


def form(c: TestClient, url: str, data: dict, page: str):
    return c.post(url, data={**data, "csrf_token": token(c, page)}, follow_redirects=False)


def test_collector_pages(client):
    login(client, "collector", identifier="B-10452", pin="1234")
    for url in ("/c", "/c/wallet", "/c/wallet?tab=send", "/c/sales", "/c/score", "/c/goals", "/c/points",
                "/c/referral", "/c/card", "/c/services", "/c/hotspots", "/c/voice", "/c/more"):
        r = client.get(url)
        assert r.status_code == 200, url
    assert "152.50" in client.get("/c").text


def test_point_pos_full_flow(client):
    login(client, "point", identifier="71000001", pin="4321")
    for url in ("/p", "/p/collectors", "/p/collectors/new", "/p/prices", "/p/history", "/p/history.csv",
                "/p/collectors/search?q=Ahm", "/p/cards/B-10452/print", "/p/sale/new"):
        assert client.get(url).status_code == 200, url
    assert "Ebda" in client.get("/p/sale/new").text  # « Bi3a jdida » is its own page, not the dashboard
    with SessionLocal() as db:
        ahmed = db.scalar(select(User).where(User.full_name == "Ahmed Ben Salah"))
        before = db.scalar(select(Wallet).where(Wallet.user_id == ahmed.id)).balance_millimes
        plastic = db.scalar(select(Material).where(Material.code == "plastic")).id
    r = form(client, "/p/sale/new", {"identifier": "B-10452", "client_uuid": "t-1"}, "/p")
    sale_url = r.headers["location"]
    assert client.get(sale_url).status_code == 200
    form(client, f"{sale_url}/item", {"material_id": plastic, "kg": "12,5"}, sale_url)
    form(client, f"{sale_url}/submit", {"payment_method": "wallet"}, sale_url)
    assert client.get(sale_url).status_code == 200
    bad = form(client, f"{sale_url}/confirm", {"collector_id": ahmed.id, "pin": "0000"}, sale_url)
    assert bad.headers["location"] == sale_url
    ok = form(client, f"{sale_url}/confirm", {"collector_id": ahmed.id, "pin": "1234"}, sale_url)
    assert ok.headers["location"].endswith("/receipt")
    assert "TOTAL" in client.get(ok.headers["location"]).text
    with SessionLocal() as db:
        after = db.scalar(select(Wallet).where(Wallet.user_id == ahmed.id)).balance_millimes
    # 12.5 kg x 0.600 = 7.500 DT minus insurance 12.5 x 5 millimes (Ahmed opted in)
    assert after - before == 7_500 - 62


def test_point_registers_collector(client):
    login(client, "point", identifier="71000001", pin="4321")
    r = form(client, "/p/collectors/new", {"full_name": "Slim Barbech", "id_doc_number": "09876543",
                                           "birth_date": "1980-01-01", "governorate": "Tunis",
                                           "pin": "2468", "pin_confirm": "2468"}, "/p/collectors/new")
    assert "/p/cards/" in r.headers["location"]
    assert "Slim Barbech" in client.get(r.headers["location"]).text


def test_pending_point_cannot_sell(client):
    login(client, "point", identifier="72000004", pin="4321")
    assert "En attente" in client.get("/p").text
    r = form(client, "/p/sale/new", {"identifier": "B-10452"}, "/p")
    assert r.headers["location"] == "/p"


def test_admin_pages_and_review(client):
    login(client, "partner", email="admin@raskl.tn", password="Admin2026!")
    for url in ("/admin", "/admin/fraud", "/admin/fraud?status=", "/admin/points", "/admin/users",
                "/admin/users?role=collector&q=a", "/admin/governorates", "/admin/campaigns", "/admin/audit"):
        assert client.get(url).status_code == 200, url
    with SessionLocal() as db:
        alert = db.scalar(select(FraudAlert).where(FraudAlert.status == "contested"))
        sale_id = alert.sale_id
    form(client, f"/admin/fraud/{sale_id}/validate", {"note": "photo OK"}, "/admin/fraud")
    with SessionLocal() as db:
        assert db.get(Sale, sale_id).status == "confirmed"
    with SessionLocal() as db:
        pid = db.scalar(select(User).where(User.phone == "72000004")).id
    from app.models import CollectionPoint
    with SessionLocal() as db:
        cp = db.scalar(select(CollectionPoint).where(CollectionPoint.owner_user_id == pid)).id
    form(client, f"/admin/points/{cp}/verify", {}, "/admin/points")
    with SessionLocal() as db:
        assert db.get(CollectionPoint, cp).verified


def test_partner_sees_only_consents(client):
    login(client, "partner", email="partner@raskl.tn", password="Partner2026!")
    html = client.get("/partner").text
    assert "Ahmed Ben Salah" in html and "Bilel" not in html
    with SessionLocal() as db:
        ahmed = db.scalar(select(User).where(User.full_name == "Ahmed Ben Salah")).id
        bilel = db.scalar(select(User).where(User.full_name == "Bilel Khelifi")).id
    assert client.get(f"/partner/profiles/{ahmed}").status_code == 200
    assert "ATTESTATION" in client.get(f"/partner/profiles/{ahmed}/attestation").text
    assert client.get(f"/partner/profiles/{bilel}", follow_redirects=False).headers["location"] == "/partner"
    assert client.get(f"/partner/profiles/{bilel}/attestation").status_code == 403
    r = form(client, f"/partner/profiles/{ahmed}/decision", {"decision": "approve", "amount": "300"},
             f"/partner/profiles/{ahmed}")
    assert r.status_code == 303
    assert "Accord de principe" in client.get("/partner/portfolio").text
