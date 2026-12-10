"""Phase 2: declare from the phone -> point inbox -> real weight -> PIN -> payment; refuse/report; cash in/out; fees."""
import io
import os
import tempfile

os.environ["SMS_MODE"] = "demo"  # tests must NEVER send real SMS
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(tempfile.mkdtemp(), 'phase2.db')}")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Card, Material, Report, Sale, User, Wallet  # noqa: E402
from app.services import wallet as wallet_svc  # noqa: E402
from scripts import seed  # noqa: E402
from tests.test_flows import form, login, token  # noqa: E402


@pytest.fixture()
def clients():
    seed.main()
    with TestClient(app) as barbech, TestClient(app) as point, TestClient(app) as admin:
        yield barbech, point, admin


def jpeg(color=(200, 30, 30)) -> bytes:
    img = Image.new("RGB", (64, 64), color)
    for x in range(0, 64, 8):  # some texture so the pHash is meaningful
        for y in range(0, 64, 4):
            img.putpixel((x, y), (x * 3 % 255, y * 4 % 255, 90))
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    return buf.getvalue()


def bal(db, name=None, phone=None) -> int:
    u = db.scalar(select(User).where(User.full_name == name) if name else select(User).where(User.phone == phone))
    return db.scalar(select(Wallet).where(Wallet.user_id == u.id)).balance_millimes


def declare(c, photo: bytes, kg="10"):
    with SessionLocal() as db:
        plastic = db.scalar(select(Material).where(Material.code == "plastic")).id
        tunis = db.scalar(select(User).where(User.phone == "71000001")).collection_point.id \
            if hasattr(User, "collection_point") else None
    if tunis is None:
        from app.models import CollectionPoint
        with SessionLocal() as db:
            tunis = db.scalar(select(CollectionPoint).where(CollectionPoint.name == "Tunis Recycle")).id
    r = c.post("/c/declare", data={"csrf_token": token(c, "/c/declare"), "point_id": tunis, f"kg_{plastic}": kg},
               files={f"photo_{plastic}": ("p.jpg", photo, "image/jpeg")}, follow_redirects=False)
    assert r.status_code == 303, r.text[:300]
    with SessionLocal() as db:
        return db.scalar(select(Sale).where(Sale.status == "declared", Sale.point_id == tunis)
                         .order_by(Sale.id.desc())), plastic


def test_everyone_has_a_unique_card_and_new_pages(clients):
    barbech, point, admin = clients
    with SessionLocal() as db:
        codes = db.scalars(select(Card.code)).all()
        assert len(codes) == len(set(codes))
        assert all(db.scalar(select(Card).where(Card.user_id == u.id))
                   for u in db.scalars(select(User).where(User.role.in_(("collector", "point")))))
    login(barbech, "collector", identifier="B-10452", pin="1234")
    assert barbech.get("/c/declare").status_code == 200
    login(point, "point", identifier="71000001", pin="4321")
    for url in ("/p/inbox", "/p/wallet", "/p/wallet?tab=cashout", "/p/wallet?tab=recharge", "/p/card",
                "/p/history?status=unpaid"):
        assert point.get(url).status_code == 200, url
    assert "Sana" in point.get("/p/inbox").text  # seeded declaration
    login(admin, "partner", email="admin@raskl.tn", password="Admin2026!")
    assert "Bilel" in admin.get("/admin/reports").text


def test_declare_accept_pin_payment(clients):
    barbech, point, _ = clients
    login(barbech, "collector", identifier="B-10452", pin="1234")
    sale, plastic = declare(barbech, jpeg())
    assert sale.channel == "phone" and sale.total_millimes == 6_000  # 10 kg x 0.600 declared
    login(point, "point", identifier="71000001", pin="4321")
    with SessionLocal() as db:
        ahmed0, point0 = bal(db, "Ahmed Ben Salah"), bal(db, phone="71000001")
        item = db.get(Sale, sale.id).items[0].id
    # the point weighs for real: 9.5 kg (its weight wins), pays from its wallet
    r = form(point, f"/p/inbox/{sale.id}/accept", {f"kg_{item}": "9,5", "payment_method": "wallet"}, "/p/inbox")
    assert r.headers["location"] == f"/p/sale/{sale.id}"
    with SessionLocal() as db:
        s = db.get(Sale, sale.id)
        assert s.status == "pending_confirmation" and s.total_millimes == 5_700
        ahmed_id = s.participants[0].collector_id
    ok = form(point, f"/p/sale/{sale.id}/confirm", {"collector_id": ahmed_id, "pin": "1234"}, f"/p/sale/{sale.id}")
    assert ok.headers["location"].endswith("/receipt")
    with SessionLocal() as db:
        s = db.get(Sale, sale.id)
        assert s.status == "confirmed" and s.paid
        assert point0 - bal(db, phone="71000001") == 5_700  # money really leaves the point wallet
        assert bal(db, "Ahmed Ben Salah") - ahmed0 == 5_700 - round(9.5 * 5)  # minus micro-insurance


def test_reused_photo_is_flagged(clients):
    barbech, _, _ = clients
    login(barbech, "collector", identifier="B-10452", pin="1234")
    first, _ = declare(barbech, jpeg((10, 120, 60)))
    second, _ = declare(barbech, jpeg((10, 120, 60)))
    assert first.risk_level != "high"
    assert second.risk_level == "high"


def test_pay_later_then_settle(clients):
    """The point's wallet is empty: the collector chooses to wait -> debt with a deadline, then the point pays
    the rest + the waiting bonus."""
    barbech, point, _ = clients
    login(barbech, "collector", identifier="B-10452", pin="1234")
    sale, _ = declare(barbech, jpeg((30, 30, 200)))
    login(point, "point", identifier="71000001", pin="4321")
    with SessionLocal() as db:
        s = db.get(Sale, sale.id)
        item, ahmed_id = s.items[0].id, s.participants[0].collector_id
        set_point_balance(db, "71000001", 0)
    form(point, f"/p/inbox/{sale.id}/accept", {f"kg_{item}": "10", "payment_method": "wallet"}, "/p/inbox")
    # no choice -> refused, nothing happens
    form(point, f"/p/sale/{sale.id}/confirm", {"collector_id": ahmed_id, "pin": "1234"}, f"/p/sale/{sale.id}")
    with SessionLocal() as db:
        assert db.get(Sale, sale.id).status == "pending_confirmation"
    form(point, f"/p/sale/{sale.id}/confirm", {"collector_id": ahmed_id, "pin": "1234", "fallback": "wait"},
         f"/p/sale/{sale.id}")
    with SessionLocal() as db:
        s = db.get(Sale, sale.id)
        assert s.status == "confirmed" and not s.paid and s.due_at and s.paid_millimes == 0
        before = bal(db, "Ahmed Ben Salah")
        set_point_balance(db, "71000001", 100_000)
    assert f"/p/sale/{sale.id}/settle" in point.get("/p/history?status=unpaid").text
    form(point, f"/p/sale/{sale.id}/settle", {"method": "wallet"}, "/p/history")
    with SessionLocal() as db:
        s = db.get(Sale, sale.id)
        assert s.paid and s.wait_fee_millimes == round(s.total_millimes * 0.005)  # 1st day: 0.5 %
        assert bal(db, "Ahmed Ben Salah") > before


def set_point_balance(db, phone: str, millimes: int) -> None:
    u = db.scalar(select(User).where(User.phone == phone))
    db.scalar(select(Wallet).where(Wallet.user_id == u.id)).balance_millimes = millimes
    db.commit()


def test_refuse_with_report_and_admin_decides(clients):
    barbech, point, admin = clients
    login(barbech, "collector", identifier="B-10452", pin="1234")
    sale, _ = declare(barbech, jpeg((90, 90, 20)))
    login(point, "point", identifier="71000001", pin="4321")
    form(point, f"/p/inbox/{sale.id}/report", {"reason": "no_material", "message": "ma jab chay"}, "/p/inbox")
    with SessionLocal() as db:
        assert db.get(Sale, sale.id).status == "refused"
        rep = db.scalar(select(Report).where(Report.sale_id == sale.id))
        assert rep and rep.status == "open"
    login(admin, "partner", email="admin@raskl.tn", password="Admin2026!")
    form(admin, f"/admin/reports/{rep.id}/founded", {"note": "photos vides"}, "/admin/reports")
    with SessionLocal() as db:
        rep = db.get(Report, rep.id)
        assert rep.status == "founded" and rep.points_cut == 50
    assert "refused" in barbech.get("/c/sales").text or "Refus" in barbech.get("/c/sales").text


def test_cash_in_out_and_transfer_fee(clients):
    _, point, _ = clients
    login(point, "point", identifier="71000001", pin="4321")
    with SessionLocal() as db:
        a0, p0 = bal(db, "Ahmed Ben Salah"), bal(db, phone="71000001")
    form(point, "/p/wallet/cashin", {"identifier": "B-10452", "pin": "1234", "amount": "20"}, "/p/wallet")
    form(point, "/p/wallet/cashout", {"identifier": "B-10452", "pin": "1234", "amount": "5"}, "/p/wallet")
    bad = form(point, "/p/wallet/cashout", {"identifier": "B-10452", "pin": "0000", "amount": "5"}, "/p/wallet")
    assert bad.status_code == 303
    with SessionLocal() as db:
        assert bal(db, "Ahmed Ben Salah") - a0 == 15_000
        assert p0 - bal(db, phone="71000001") == 15_000
    assert wallet_svc.transfer_fee(5_000) == 100 and wallet_svc.transfer_fee(50_000) == 500
    assert wallet_svc.transfer_fee(500_000) == 1_000


def test_material_ai():
    from pathlib import Path

    from app.services import material_ai
    assert material_ai.available()
    m = material_ai.metrics()
    assert m and m["accuracy"] > 0.8
    sample = sorted(Path("data/downloads/trashnet/metal").glob("*.jpg"))
    if sample:  # dataset present locally
        r = material_ai.predict(Image.open(sample[0]))
        assert r and r["code"] in m["classes"] and 0 <= r["conf"] <= 1


def test_nearby_reputation_wallet_history(clients):
    barbech, _, _ = clients
    login(barbech, "collector", identifier="22000012", pin="1234")  # Karim: La Marsa owes him money
    html = barbech.get("/c/nearby?lat=36.85&lng=10.2").text
    assert "La Marsa Eco" in html and "Rod belek" in html and "Ykhalles fel wa9t" in html
    w = barbech.get("/c/wallet?flow=in&period=90").text
    assert "Flous testanna-hom" in w and "rasid:" in w
    assert barbech.get("/c/wallet?flow=out&period=all").status_code == 200
    assert barbech.get("/c/declare?point=1").status_code == 200


def test_fast_cashout_lowers_wallet_score(clients):
    from app.services import scoring
    with SessionLocal() as db:
        walid = db.scalar(select(User).where(User.phone == "22000013"))
        rim = db.scalar(select(User).where(User.phone == "22000011"))
        ws, rs = scoring.compute(db, walid), scoring.compute(db, rim)
    wal = {d["dim"]: d for d in ws["breakdown"]}["wallet"]
    assert wal["pct"] < 0.3 and any("Khalli chwaya" in t for t in wal["tips"])
    assert rs["total"] > ws["total"]


def _bal(phone=None, name=None):
    with SessionLocal() as db:
        return bal(db, name, phone)


def test_money_rules_pin_and_balance(clients):
    barbech, _, _ = clients
    login(barbech, "collector", identifier="B-10452", pin="1234")
    b0 = _bal(name="Ahmed Ben Salah")
    # no more withdrawal from the app: cash only at a point
    assert form(barbech, "/c/wallet/withdraw", {"amount": "5", "pin": "1234"}, "/c/wallet").headers["location"] == "/c/wallet"
    # more than the balance -> refused, nothing moves
    form(barbech, "/c/wallet/send", {"to": "22000011", "amount": "9999", "pin": "1234"}, "/c/wallet")
    form(barbech, "/c/wallet/send", {"to": "22000011", "amount": "nan", "pin": "1234"}, "/c/wallet")
    # wrong PIN -> refused
    form(barbech, "/c/wallet/send", {"to": "22000011", "amount": "10", "pin": "9999"}, "/c/wallet")
    assert _bal(name="Ahmed Ben Salah") == b0
    # good: 10 DT + 0.100 fee, and the popup shows before -> after
    form(barbech, "/c/wallet/send", {"to": "22000011", "amount": "10", "pin": "1234"}, "/c/wallet")
    assert b0 - _bal(name="Ahmed Ben Salah") == 10_100
    html = barbech.get("/c/wallet").text
    assert "moneyDone(" in html and "Frais (1 %)" in html
    assert "moneyDone(" not in barbech.get("/c/wallet").text  # shown once


def test_cha9a9a_locked_until_goal(clients):
    from app.models import SavingsGoal
    barbech, _, _ = clients
    login(barbech, "collector", identifier="B-10452", pin="1234")
    form(barbech, "/c/goals", {"title": "Moto", "kind": "moto", "target": "20"}, "/c/goals")
    with SessionLocal() as db:
        g = db.scalar(select(SavingsGoal).where(SavingsGoal.title == "Moto"))
        gid = g.id
    b0 = _bal(name="Ahmed Ben Salah")
    form(barbech, f"/c/goals/{gid}/save", {"amount": "15", "pin": "1234"}, "/c/goals")
    assert b0 - _bal(name="Ahmed Ben Salah") == 15_000  # left the spendable balance
    form(barbech, f"/c/goals/{gid}/break", {"pin": "1234"}, "/c/goals")  # locked: 15 / 20
    with SessionLocal() as db:
        assert db.get(SavingsGoal, gid).saved_millimes == 15_000
    form(barbech, f"/c/goals/{gid}/save", {"amount": "50", "pin": "1234"}, "/c/goals")  # capped at 5
    assert b0 - _bal(name="Ahmed Ben Salah") == 20_000
    form(barbech, f"/c/goals/{gid}/break", {"pin": "1234"}, "/c/goals")  # goal reached: opens
    with SessionLocal() as db:
        g = db.get(SavingsGoal, gid)
        assert g.status == "opened" and g.saved_millimes == 0
    assert _bal(name="Ahmed Ben Salah") == b0
    assert "cha9a9ati" in barbech.get("/c/goals").text


def test_gifts_do_not_cost_points(clients):
    from app.models import PointsLedger
    from sqlalchemy import func
    barbech, _, _ = clients
    login(barbech, "collector", identifier="22000011", pin="1234")  # Rim: > 500 points earned
    with SessionLocal() as db:
        rim = db.scalar(select(User).where(User.phone == "22000011")).id
        total = lambda: db.scalar(select(func.sum(PointsLedger.amount)).where(PointsLedger.user_id == rim))
        p0 = total()
    assert p0 >= 500
    form(barbech, "/c/points/claim", {"gift": "voucher10"}, "/c/points")
    form(barbech, "/c/points/claim", {"gift": "voucher10"}, "/c/points")  # twice -> refused
    form(barbech, "/c/points/claim", {"gift": "cart"}, "/c/points")  # 5000 not reached -> refused
    with SessionLocal() as db:
        gifts = db.scalars(select(PointsLedger).where(PointsLedger.user_id == rim, PointsLedger.reason == "gift")).all()
        assert len(gifts) == 1
        assert db.scalar(select(func.sum(PointsLedger.amount)).where(PointsLedger.user_id == rim)) == p0
    assert "RSK-" in barbech.get("/c/points").text


def test_bill_payment_pin_and_pdf_receipt(clients):
    from app.models import Bill, WalletTransaction
    barbech, other, _ = clients
    login(barbech, "collector", identifier="B-10452", pin="1234")
    b0 = _bal(name="Ahmed Ben Salah")
    # without PIN / wrong PIN: nothing paid
    form(barbech, "/c/wallet/bill", {"provider": "STEG", "ref": "0123456789", "amount": "36"}, "/c/wallet")
    form(barbech, "/c/wallet/bill", {"provider": "STEG", "ref": "0123456789", "amount": "36", "pin": "0000"}, "/c/wallet")
    # more than the balance: refused
    form(barbech, "/c/wallet/bill", {"provider": "STEG", "ref": "0123456789", "amount": "999", "pin": "1234"}, "/c/wallet")
    assert _bal(name="Ahmed Ben Salah") == b0
    form(barbech, "/c/wallet/bill", {"provider": "STEG", "ref": "0123456789", "amount": "36", "pin": "1234"}, "/c/wallet")
    assert b0 - _bal(name="Ahmed Ben Salah") == 36_000
    with SessionLocal() as db:
        bill = db.scalar(select(Bill).order_by(Bill.id.desc()))
        tx = db.scalar(select(WalletTransaction).where(WalletTransaction.ref_type == "bill",
                                                       WalletTransaction.ref_id == bill.id))
        assert bill.ref == "0123456789" and bill.status == "paid" and tx.amount_millimes == -36_000
    html = barbech.get("/c/wallet").text
    assert f"/c/wallet/tx/{tx.id}/receipt.pdf" in html  # button in the popup + history
    r = barbech.get(f"/c/wallet/tx/{tx.id}/receipt.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:4] == b"%PDF"
    assert "attachment" in r.headers["content-disposition"]
    # someone else cannot download it
    login(other, "collector", identifier="22000011", pin="1234")
    assert other.get(f"/c/wallet/tx/{tx.id}/receipt.pdf").status_code == 404
