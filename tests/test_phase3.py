"""Phase 3: referral end-to-end, ratings both ways, live score history, point prices, partner decision."""
import os
import re
import tempfile

os.environ["SMS_MODE"] = "demo"  # tests must NEVER send real SMS
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(tempfile.mkdtemp(), 'phase3.db')}")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (CollectionPoint, Material, PointPrice, PointsLedger, Rating, Referral,  # noqa: E402
                        ScoreSnapshot, User)
from app.services import scoring  # noqa: E402
from scripts import seed  # noqa: E402
from tests.test_flows import HX, form, login, token  # noqa: E402


@pytest.fixture()
def clients():
    seed.main()
    with TestClient(app) as a, TestClient(app) as b:
        yield a, b


def user(db, name=None, phone=None) -> User:
    return db.scalar(select(User).where(User.full_name == name) if name else select(User).where(User.phone == phone))


def pos_sale(point: TestClient, identifier: str, kg="10") -> str:
    """The point sells for a collector at the counter; returns the sale url (waiting for the collector PIN)."""
    with SessionLocal() as db:
        plastic = db.scalar(select(Material).where(Material.code == "plastic")).id
    r = form(point, "/p/sale/new", {"identifier": identifier}, "/p")
    url = r.headers["location"]
    form(point, f"{url}/item", {"material_id": plastic, "kg": kg}, url)
    form(point, f"{url}/submit", {"payment_method": "wallet"}, url)
    return url


def test_referral_register_first_sale_bonus(clients):
    newbie, point = clients
    with SessionLocal() as db:
        ahmed = user(db, "Ahmed Ben Salah")
        code, pts0 = ahmed.referral_code, sum(p.amount for p in db.scalars(
            select(PointsLedger).where(PointsLedger.user_id == ahmed.id, PointsLedger.status == "granted")))
    h = {**HX, "X-CSRF-Token": token(newbie)}
    r = newbie.post("/auth/register", headers=h, data={
        "role": "collector", "full_name": "Sami Ben Ali", "phone": "22 333 444", "birth_date": "1995-01-01",
        "governorate": "Tunis", "referral_code": code.lower(), "heard_from": "point",
        "collector_profile": "main", "main_goal": "equipment"})
    otp = re.search(r"tracking-\[\.3em\] ml-1\">(\d{6})<", r.text).group(1)  # demo mode: OTP shown on screen
    newbie.post("/auth/otp/verify", headers=h, data={"otp": otp})
    r = newbie.post("/auth/register/pin", headers=h, data={"pin": "5678", "pin_confirm": "5678"})
    assert r.headers.get("HX-Redirect") == "/c"
    with SessionLocal() as db:
        sami = user(db, phone="22333444")
        ref = db.scalar(select(Referral).where(Referral.newcomer_id == sami.id))
        assert ref and ref.sponsor_id == ahmed.id and ref.status == "pending"
        sami_id = sami.id
    # first confirmed sale -> the referral is granted, both get their bonus
    login(point, "point", identifier="71000001", pin="4321")
    url = pos_sale(point, "22333444")
    ok = form(point, f"{url}/confirm", {"collector_id": sami_id, "pin": "5678"}, url)
    assert ok.headers["location"].endswith("/receipt")
    with SessionLocal() as db:
        assert db.scalar(select(Referral).where(Referral.newcomer_id == sami_id)).status == "granted"
        got = {p.user_id: p.amount for p in db.scalars(select(PointsLedger).where(PointsLedger.reason == "referral"))}
        assert got.get(ahmed.id) == 50 and got.get(sami_id) == 20
        # Sami's first score snapshot exists, with the sale as the reason
        snap = scoring.latest(db, sami_id)
        assert snap and snap.total > 0 and "m2akda" in (snap.reason or "")
        assert sum(p.amount for p in db.scalars(select(PointsLedger).where(
            PointsLedger.user_id == ahmed.id, PointsLedger.status == "granted"))) == pts0 + 50


def test_ratings_both_ways(clients):
    barbech, point = clients
    login(barbech, "collector", identifier="B-10452", pin="1234")
    page = barbech.get("/c").text
    m = re.search(r'action="/c/rate/(\d+)"', page)
    assert m, "dashboard should invite Ahmed to rate a recent sale"
    sid = int(m.group(1))
    assert form(barbech, f"/c/rate/{sid}", {"stars": "9"}, "/c").status_code == 303  # refused: out of range
    form(barbech, f"/c/rate/{sid}", {"stars": "4", "comment": "Khlas fel wa9t · Wazn s7i7"}, "/c")
    with SessionLocal() as db:
        r = db.scalar(select(Rating).where(Rating.sale_id == sid, Rating.rater_id == user(db, "Ahmed Ben Salah").id))
        from app.models import Sale
        owner = db.get(CollectionPoint, db.get(Sale, sid).point_id).owner_user_id
        assert r.stars == 4 and r.target_id == owner
    form(barbech, f"/c/rate/{sid}", {"stars": "1"}, "/c")  # twice -> refused
    with SessionLocal() as db:
        assert db.query(Rating).filter(Rating.sale_id == sid, Rating.stars == 1).count() == 0
    assert 'action="/c/rate/' not in barbech.get("/c").text  # cooldown: no new prompt right away
    # the point rates its collector; "Ba3d" (skip) also counts as answered
    login(point, "point", identifier="71000001", pin="4321")
    m = re.search(r'action="/p/rate/(\d+)"', point.get("/p").text)
    assert m
    form(point, f"/p/rate/{m.group(1)}", {"skip": "1"}, "/p")
    with SessionLocal() as db:
        assert db.scalar(select(Rating.stars).where(Rating.sale_id == int(m.group(1)),
                                                  Rating.rater_id == user(db, phone="71000001").id)) == 0
    # stars are visible where people choose: nearby points (collector side) and the inbox (point side)
    assert "/5</b>" in barbech.get("/c/nearby").text


def test_score_moves_with_events_and_history_is_visible(clients):
    barbech, _ = clients
    login(barbech, "collector", identifier="22000011", pin="1234")  # Rim: 1 bill in 3 months -> a 2nd one counts
    with SessionLocal() as db:
        walid = user(db, phone="22000011")
        n0 = db.query(ScoreSnapshot).filter(ScoreSnapshot.user_id == walid.id).count()
        s0 = scoring.compute(db, walid)["total"]
    assert n0 > 3  # replayed weekly history from the seed
    form(barbech, "/c/wallet/bill", {"provider": "SONEDE", "ref": "998877", "amount": "10", "pin": "1234"},
         "/c/wallet")
    with SessionLocal() as db:
        s1 = scoring.compute(db, walid)["total"]
        last = scoring.latest(db, walid.id)
        assert s1 > s0 and last.total == s1 and "SONEDE" in last.reason
    html = barbech.get("/c/score").text
    assert "Kifech score mte3ek tbna" in html and "SONEDE" in html and f"+{s1 - s0}" in html


def test_point_sets_its_prices_and_sees_market(clients):
    _, point = clients
    login(point, "point", identifier="71000001", pin="4321")
    html = point.get("/p/prices").text
    assert "Points lo5rin" in html and "moyenne" in html
    with SessionLocal() as db:
        tunis = db.scalar(select(CollectionPoint).where(CollectionPoint.name == "Tunis Recycle"))
        plastic = db.scalar(select(Material).where(Material.code == "plastic")).id
    form(point, "/p/prices", {f"price_{plastic}": "0,750"}, "/p/prices")
    form(point, "/p/prices", {f"price_{plastic}": "abc"}, "/p/prices")  # bad value: ignored, not zeroed
    with SessionLocal() as db:
        pp = db.scalar(select(PointPrice).where(PointPrice.point_id == tunis.id, PointPrice.material_id == plastic))
        assert pp.price_millimes_per_kg == 750
    # the new price is what the next ticket uses: 10 kg x 0.750
    url = pos_sale(point, "B-10452")
    assert "7.50 DT" in point.get(url).text


def test_founded_report_lowers_score(clients):
    admin, _ = clients
    login(admin, "partner", email="admin@raskl.tn", password="Admin2026!")
    from app.models import Report
    with SessionLocal() as db:
        rep = db.scalar(select(Report).where(Report.status == "open"))
        target = db.get(User, rep.target_id)
        before = scoring.compute(db, target)["total"]
    form(admin, f"/admin/reports/{rep.id}/founded", {"note": "test"}, "/admin/reports")
    with SessionLocal() as db:
        target = db.get(User, rep.target_id)
        after = scoring.compute(db, target)["total"]
        assert after < before
        assert "Signalement" in (scoring.latest(db, target.id).reason or "")


def test_declared_sale_reaches_point_live(clients):
    barbech, point = clients
    login(point, "point", identifier="71000001", pin="4321")
    n0 = point.get("/p/inbox/ping").json()["count"]
    login(barbech, "collector", identifier="B-10452", pin="1234")
    with SessionLocal() as db:
        plastic = db.scalar(select(Material).where(Material.code == "plastic")).id
        tunis = db.scalar(select(CollectionPoint).where(CollectionPoint.name == "Tunis Recycle")).id
    r = barbech.post("/c/declare", data={"csrf_token": token(barbech, "/c/declare"), "point_id": tunis,
                                         f"kg_{plastic}": "7"}, follow_redirects=False)
    assert r.status_code == 303
    j = point.get("/p/inbox/ping").json()
    assert j["count"] == n0 + 1 and "Ahmed" in j["last"] and "7.0 kg" in j["last"]


def test_goals_page_ai_plan_and_profile_scoring(clients):
    barbech, _ = clients
    login(barbech, "collector", identifier="B-10452", pin="1234")
    html = barbech.get("/c/goals").text
    assert "Ahdefi &amp; cha9a9ati" in html or "Ahdefi & cha9a9ati" in html
    assert "Plan IA" in html and "Nasi7a" in html or "nasi7a" in html
    from app.services import planner
    with SessionLocal() as db:
        ahmed = user(db, "Ahmed Ben Salah")
        p = planner.plan(db, ahmed, target=300_000)
        assert len(p["plans"]) == 3 and p["best"]["months80"] <= 12
        rates = [x["rate"] for x in p["plans"]]
        assert rates == list(planner.RATES["main"])
        # same data, other profile -> other weights
        r_main = scoring.compute(db, ahmed)
        ahmed.collector_profile = "occasional"
        r_occ = scoring.compute(db, ahmed)
        db.rollback()
        w = lambda r: {d["dim"]: d["weight"] for d in r["breakdown"] if d["weight"]}  # noqa: E731
        assert w(r_main)["activity"] == 35 and w(r_occ)["activity"] == 15
    assert "enti bel dhat" in barbech.get("/c/score").text


def test_point_score_loyalty_and_admin_watch(clients):
    admin, point = clients
    with SessionLocal() as db:
        marsa = db.scalar(select(CollectionPoint).where(CollectionPoint.name == "La Marsa Eco"))
        manouba = db.scalar(select(CollectionPoint).where(CollectionPoint.name == "Manouba Plast"))
        assert scoring.point_score(db, marsa)["total"] < 60 < scoring.point_score(db, manouba)["total"]
    # 3 sales of the same collector at the same point within 30 days -> loyalty points for the point
    login(point, "point", identifier="71000001", pin="4321")
    with SessionLocal() as db:
        owner = user(db, phone="71000001").id
        before = sum(p.amount for p in db.scalars(select(PointsLedger).where(
            PointsLedger.user_id == owner, PointsLedger.reason == "loyalty")))
        newbie = User(role="collector", full_name="Test Fidel", phone="22777666",
                      pin_hash=__import__("app.security", fromlist=["hash_secret"]).hash_secret("1234"))
        db.add(newbie)
        db.commit()
        nid = newbie.id
    for _ in range(3):
        url = pos_sale(point, "22777666", kg="2")
        form(point, f"{url}/confirm", {"collector_id": nid, "pin": "1234"}, url)
    with SessionLocal() as db:
        after = sum(p.amount for p in db.scalars(select(PointsLedger).where(
            PointsLedger.user_id == owner, PointsLedger.reason == "loyalty")))
        assert after - before == 15
    login(admin, "partner", email="admin@raskl.tn", password="Admin2026!")
    html = admin.get("/admin/watch").text
    assert "Photos utilisées dans plusieurs ventes (1)" in html and "Bilel" in html
    assert "La Marsa Eco" in html
    assert "À surveiller maintenant" in admin.get("/admin").text
