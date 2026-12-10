"""The point cannot pay everything from its wallet: the collector chooses (partial, wait, cash, elsewhere)."""
import os
import tempfile
from datetime import datetime, timedelta

os.environ["SMS_MODE"] = "demo"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(tempfile.mkdtemp(), 'wait.db')}")  # never raskl.db

from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal
from app.models import CollectionPoint, PointsLedger, Sale, ScoreSnapshot, User
from app.services import sales as sales_svc
from app.services import scoring
from tests.test_flows import form, login
from tests.test_phase2 import bal, clients, declare, jpeg, set_point_balance  # noqa: F401  (fixture)


def _accepted(barbech, point, color, balance):
    login(barbech, "collector", identifier="B-10452", pin="1234")
    sale, _ = declare(barbech, jpeg(color))
    login(point, "point", identifier="71000001", pin="4321")
    with SessionLocal() as db:
        s = db.get(Sale, sale.id)
        item, cid = s.items[0].id, s.participants[0].collector_id
        set_point_balance(db, "71000001", balance)
    form(point, f"/p/inbox/{sale.id}/accept", {f"kg_{item}": "10", "payment_method": "wallet"}, "/p/inbox")
    return sale.id, cid


def test_partial_now_rest_later_and_auto_settle_on_recharge(clients):
    barbech, point, _ = clients
    sid, cid = _accepted(barbech, point, (200, 30, 30), 2_000)
    form(point, f"/p/sale/{sid}/confirm", {"collector_id": cid, "pin": "1234", "fallback": "partial"}, f"/p/sale/{sid}")
    with SessionLocal() as db:
        s = db.get(Sale, sid)
        assert s.status == "confirmed" and s.paid_millimes == 2_000 and not s.paid
    # money comes into the point's wallet: the debt is paid first, automatically, with the bonus
    form(point, "/p/wallet/recharge", {"amount": "50"}, "/p/wallet?tab=recharge")
    with SessionLocal() as db:
        s = db.get(Sale, sid)
        assert s.paid and s.wait_fee_millimes > 0
        assert db.scalar(select(PointsLedger).where(PointsLedger.reason == "wait", PointsLedger.ref_id == sid))


def test_elsewhere_cancels_without_penalty_for_the_collector(clients):
    barbech, point, _ = clients
    sid, cid = _accepted(barbech, point, (30, 200, 30), 0)
    with SessionLocal() as db:
        before = scoring.compute(db, db.get(User, cid))["breakdown"]
    form(point, f"/p/sale/{sid}/confirm", {"collector_id": cid, "pin": "1234", "fallback": "elsewhere"},
         f"/p/sale/{sid}")
    with SessionLocal() as db:
        s = db.get(Sale, sid)
        assert s.status == "cancelled"
        after = scoring.compute(db, db.get(User, cid))["breakdown"]
        rel = lambda b: next(d["pct"] for d in b if d["dim"] == "reliability")  # noqa: E731
        assert rel(after) == rel(before)
        owner = db.scalar(select(User).where(User.phone == "71000001"))
        reasons = db.scalars(select(ScoreSnapshot.reason).where(ScoreSnapshot.user_id == owner.id)).all()
        assert any("t5asret" in (r or "") for r in reasons)  # the point sees why, in its score history


def test_overdue_penalty_in_point_history(clients):
    barbech, point, _ = clients
    sid, cid = _accepted(barbech, point, (60, 60, 200), 0)
    form(point, f"/p/sale/{sid}/confirm", {"collector_id": cid, "pin": "1234", "fallback": "wait"}, f"/p/sale/{sid}")
    with SessionLocal() as db:
        s = db.get(Sale, sid)
        s.confirmed_at = datetime.now() - timedelta(days=3, hours=12)
        s.due_at = datetime.now() - timedelta(days=1)  # deadline passed
        db.commit()
        pt = db.scalar(select(CollectionPoint).where(CollectionPoint.name == "Tunis Recycle"))
        score_before = scoring.point_score(db, pt)["total"]
    assert point.get("/p").status_code == 200  # dashboard notes the overdue debt
    with SessionLocal() as db:
        pt = db.scalar(select(CollectionPoint).where(CollectionPoint.name == "Tunis Recycle"))
        owner = db.scalar(select(User).where(User.phone == "71000001"))
        reasons = db.scalars(select(ScoreSnapshot.reason).where(ScoreSnapshot.user_id == owner.id)).all()
        assert any(r and r.startswith("Pénalité: dette #%d" % sid) for r in reasons)
        assert sales_svc.overdue_debts(db, pt)
        assert sales_svc.debt_now(db.get(Sale, sid))["rate"] == 0.02  # 3.5 days = 4 started days x 0.5 %
        # a point with an overdue debt cannot offer « wait » again
        sale2 = db.get(Sale, sid)
        try:
            sales_svc.choose_fallback(db, sale2, "wait")
            raise AssertionError("should be refused")
        except sales_svc.SaleError:
            db.rollback()
        assert score_before <= 100


def test_point_cancel_is_not_a_rejection(clients):
    barbech, point, _ = clients
    sid, cid = _accepted(barbech, point, (120, 120, 20), 100_000)
    form(point, f"/p/sale/{sid}/cancel", {}, f"/p/sale/{sid}")
    with SessionLocal() as db:
        assert db.get(Sale, sid).status == "cancelled"


def test_cash_choice_pays_at_once_but_counts_less_for_the_point(clients):
    barbech, point, _ = clients
    sid, cid = _accepted(barbech, point, (200, 200, 30), 0)
    form(point, f"/p/sale/{sid}/confirm", {"collector_id": cid, "pin": "1234", "fallback": "cash"}, f"/p/sale/{sid}")
    with SessionLocal() as db:
        s = db.get(Sale, sid)
        assert s.status == "confirmed" and s.paid and s.payment_method == "cash"
        pt = db.scalar(select(CollectionPoint).where(CollectionPoint.name == "Tunis Recycle"))
        assert scoring.CASH_WEIGHT < 1 and "cash" in str(scoring.point_score(db, pt)["dims"][0]["reasons"])


def test_net_savings_and_goal_points():
    """Filling and emptying a small jar again and again proves nothing; a real goal (>= 20 DT, 30 days) stays a
    proof and earns +20 points when reached."""
    from app.models import SavingsGoal, Wallet, WalletTransaction
    from app.services import wallet as wallet_svc
    from scripts import seed
    seed.main()
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.phone == "23000001"))
        w = db.scalar(select(Wallet).where(Wallet.user_id == u.id))
        txs = lambda: db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == w.id)).all()  # noqa: E731
        base = scoring.net_savings(db, txs())
        tiny = SavingsGoal(user_id=u.id, title="sghira", target_millimes=5_000)
        db.add(tiny)
        db.flush()
        for _ in range(3):  # fill, open, again: 15 DT in, 15 DT out
            wallet_svc.save_to_goal(db, u, tiny, 5_000)
            wallet_svc.break_goal(db, u, tiny)
            tiny.status = "active"
        db.flush()
        assert scoring.net_savings(db, txs()) == base
        assert not db.scalar(select(PointsLedger).where(PointsLedger.user_id == u.id, PointsLedger.reason == "goal"))
        real = db.scalar(select(SavingsGoal).where(SavingsGoal.user_id == u.id, SavingsGoal.title == "Charrette jdida"))
        wallet_svc.save_to_goal(db, u, real, real.target_millimes - real.saved_millimes)
        db.flush()
        assert real.status == "done"
        assert db.scalar(select(PointsLedger).where(PointsLedger.user_id == u.id, PointsLedger.reason == "goal"))
        wallet_svc.break_goal(db, u, real)
        db.flush()
        assert scoring.net_savings(db, txs()) >= base  # a real goal opened at the end stays a proof
        db.rollback()
