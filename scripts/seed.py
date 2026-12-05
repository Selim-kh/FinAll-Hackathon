"""Reset the demo in a few seconds: python -m scripts.seed

Demo values only (money simulated, people fictional). History is seeded and must be announced as such.

Demo accounts (keep them here, not in the slides):
  Ahmed (collector, card only)   card B-10452            PIN 1234
  Collectors with a phone         22 000 001 ... 22 000 006  PIN 1234
  Point "Tunis Recycle"           phone 71 000 001        PIN 4321
  Point pending verification      phone 72 000 004        PIN 4321
  Partner MicroTawfir             partner@raskl.tn        password Partner2026!
  Admin                           admin@raskl.tn          password Admin2026!
"""
import random
import uuid
from datetime import date, datetime, timedelta

from app import models  # noqa: F401
from app.database import Base, SessionLocal, engine
from app.models import (Advance, AuditLog, Campaign, Card, CollectionPoint, Consent, EcoLedger, FraudAlert,
                        Material, Partner, PointPrice, PointsLedger, Referral, Sale, SaleItem, SaleParticipant,
                        SavingsGoal, ScoreSnapshot, User, Wallet, WalletTransaction)
from app.security import hash_secret

random.seed(42)

MATERIALS = [
    ("plastic", "Plastique", "Plastique", 10),
    ("metal", "Canettes w 7did", "Canettes et métaux", 8),
    ("cardboard", "Karton", "Carton et papier", 5),
    ("glass", "Bellar", "Verre", 4),
]
PRICES = {"plastic": 600, "metal": 2000, "cardboard": 150, "glass": 100}  # millimes / kg (demo)
SALE_POINTS = 10  # reward points per confirmed sale (illustrative)


class Ctx:
    def __init__(self, db):
        self.db = db
        self.mat = {}
        self.pin_hash = hash_secret("1234")


def add_sale(ctx: Ctx, user: User, wallet: Wallet, point: CollectionPoint, when: datetime,
             kgs: dict[str, float], label: str | None = None) -> int:
    db = ctx.db
    sale = Sale(client_uuid=str(uuid.uuid4()), point_id=point.id, created_by_user_id=point.owner_user_id,
                channel="point", status="confirmed", payment_method="wallet", paid=True, risk_level="low",
                risk_score=0.05, created_at=when, confirmed_at=when)
    db.add(sale)
    db.flush()
    total = 0
    for code, kg in kgs.items():
        amount = round(kg * PRICES[code])
        total += amount
        db.add(SaleItem(sale_id=sale.id, material_id=ctx.mat[code].id, weight_g=int(kg * 1000),
                        price_per_kg_millimes=PRICES[code], amount_millimes=amount))
        db.add(EcoLedger(user_id=user.id, governorate=point.governorate, material_id=ctx.mat[code].id, kg=kg,
                         eco_points=round(kg * ctx.mat[code].eco_points_per_kg), month=when.strftime("%Y-%m"),
                         sale_id=sale.id, created_at=when))
    sale.total_millimes = total
    db.add(SaleParticipant(sale_id=sale.id, collector_id=user.id, share_pct=100, confirmed=True,
                           confirmed_at=when, confirm_method="pin"))
    main = max(kgs, key=lambda c: kgs[c] * PRICES[c])
    db.add(WalletTransaction(wallet_id=wallet.id, type="sale_credit", amount_millimes=total, ref_type="sale",
                             ref_id=sale.id, created_at=when,
                             label=label or f"Bi3 {ctx.mat[main].name_darija.lower()} – {point.name}"))
    db.add(PointsLedger(user_id=user.id, amount=SALE_POINTS, reason="sale", ref_id=sale.id, created_at=when))
    wallet.balance_millimes += total
    return total


def tx(wallet: Wallet, when: datetime, kind: str, amount: int, label: str, db) -> None:
    db.add(WalletTransaction(wallet_id=wallet.id, type=kind, amount_millimes=amount, label=label, created_at=when))
    wallet.balance_millimes += amount


def collector(ctx: Ctx, name: str, gov: str, phone: str | None, ref: str | None = None, photo: str | None = None,
              birth: date = date(1990, 5, 12)) -> tuple[User, Wallet]:
    db = ctx.db
    u = User(role="collector", full_name=name, phone=phone, pin_hash=ctx.pin_hash, governorate=gov,
             birth_date=birth, id_verified=True, referral_code=ref or f"BR{random.randint(1000, 9999)}",
             photo_path=photo, created_at=datetime.now() - timedelta(days=200))
    db.add(u)
    db.flush()
    w = Wallet(user_id=u.id)
    db.add(w)
    db.flush()
    return u, w


def main() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    ctx = Ctx(db)
    now = datetime.now().replace(second=0, microsecond=0)
    today = now.replace(hour=0, minute=0)

    for code, dar, fr, eco in MATERIALS:
        m = Material(code=code, name_darija=dar, name_fr=fr, eco_points_per_kg=eco)
        db.add(m)
        ctx.mat[code] = m
    db.flush()

    # back office
    admin = User(role="admin", full_name="Admin Raskl", email="admin@raskl.tn",
                 password_hash=hash_secret("Admin2026!"))
    puser = User(role="partner", full_name="Leila MicroTawfir", email="partner@raskl.tn",
                 password_hash=hash_secret("Partner2026!"))
    db.add_all([admin, puser])
    db.flush()
    partner = Partner(user_id=puser.id, name="MicroTawfir (démo)", kind="microfinance")
    db.add(partner)

    # 3 verified collection points
    points = []
    for name, gov, phone, owner, lat, lng in [
        ("Tunis Recycle", "Tunis", "71000001", "Karim Jaziri", 36.806, 10.181),
        ("Point Ettadhamen", "Ariana", "71000002", "Fatma Ayari", 36.838, 10.101),
        ("Sfax Raskala", "Sfax", "74000003", "Hedi Masmoudi", 34.740, 10.760),
    ]:
        o = User(role="point", full_name=owner, phone=phone, pin_hash=hash_secret("4321"), governorate=gov,
                 referral_code=f"PT{random.randint(1000, 9999)}")
        db.add(o)
        db.flush()
        p = CollectionPoint(owner_user_id=o.id, name=name, governorate=gov, lat=lat, lng=lng, verified=True,
                            verified_by_admin_id=admin.id, documents_ok=True)
        db.add(p)
        db.flush()
        for code, price in PRICES.items():
            db.add(PointPrice(point_id=p.id, material_id=ctx.mat[code].id, price_millimes_per_kg=price))
        points.append(p)
    tunis = points[0]

    # ---------------- Ahmed: card only, 6 months of history ----------------
    ahmed, aw = collector(ctx, "Ahmed Ben Salah", "Tunis", None, ref="BR5123",
                          photo="/static/img/avatar-ahmed.svg", birth=date(1986, 3, 2))
    db.add(Card(code="B-10452", user_id=ahmed.id, issued_by_point_id=tunis.id,
                created_at=now - timedelta(days=185)))
    goal = SavingsGoal(user_id=ahmed.id, title="Bech nechri 3arba jdida lel jam3", target_millimes=300_000,
                       saved_millimes=0, monthly_plan_millimes=30_000, created_at=now - timedelta(days=180))
    db.add(goal)

    month_start = today.replace(day=1)
    start = today - timedelta(days=182)
    d = start
    while d < month_start:
        growth = 0.75 + 0.45 * (d - start).days / 182  # income grows over the months
        recent = (month_start - d).days < 26  # last weeks: more regular, a bit more kg
        if recent:
            growth *= 1.1
        if random.random() < (0.8 if recent else 0.6) and d.weekday() != 6:
            kgs = {"plastic": round(random.uniform(8, 22) * growth, 1)}
            if random.random() < 0.5:
                kgs["cardboard"] = round(random.uniform(10, 30), 1)
            if random.random() < 0.35:
                kgs["metal"] = round(random.uniform(1, 4), 1)
            if random.random() < 0.25:
                kgs["glass"] = round(random.uniform(5, 20), 1)
            add_sale(ctx, ahmed, aw, random.choice(points[:2]), d + timedelta(hours=random.randint(8, 16),
                                                                               minutes=random.randint(0, 59)), kgs)
        if d.weekday() == 5 and aw.balance_millimes > 60_000:  # cash withdrawal on Saturdays
            amt = round(aw.balance_millimes * random.uniform(.45, .7), -3)
            tx(aw, d + timedelta(hours=18), "withdraw", -int(amt), "Sa7b flous (cash)", db)
        if d.day == 10:
            tx(aw, d + timedelta(hours=12), "bill", -random.choice([28_000, 31_500, 34_000]), "Khlas factourat STEG", db)
        if d.day == 15:
            tx(aw, d + timedelta(hours=12), "bill", -random.choice([9_000, 11_000]), "Khlas factourat SONEDE", db)
        if d.day == 20:
            tx(aw, d + timedelta(hours=9), "topup", -5_000, "Recharge Ooredoo", db)
        if d.day == 1 and d > start and goal.saved_millimes < 180_000:
            tx(aw, d + timedelta(hours=8), "savings_in", -30_000, "Tawfir: 3arba jdida", db)
            goal.saved_millimes += 30_000
            aw.savings_millimes += 30_000
        d += timedelta(days=1)

    # this month (fixed so the dashboard shows the inspiration numbers)
    first_days = [month_start + timedelta(days=i, hours=h) for i, h in ((0, 9), (0, 15), (1, 10), (1, 16))]
    first_days = [x if x < today - timedelta(days=2) else today - timedelta(days=3, hours=-9 - i)
                  for i, x in enumerate(first_days)]
    month_sales = [{"plastic": 30, "cardboard": 20}, {"plastic": 22, "metal": 2},
                   {"plastic": 28, "glass": 15}, {"plastic": 20, "cardboard": 25}]  # 100 kg plastic
    dec_income = sum(add_sale(ctx, ahmed, aw, tunis, when, kgs) for when, kgs in zip(first_days, month_sales))

    # last month adjust: balance before this month so that the final balance = 152.500 DT
    target_before = 152_500 - 15_000 + 36_000 + 50_000 - dec_income
    diff = aw.balance_millimes - (dec_income) - target_before
    if diff > 0:
        tx(aw, month_start - timedelta(hours=5), "withdraw", -diff, "Sa7b flous (cash)", db)
    elif diff < 0:
        tx(aw, month_start - timedelta(hours=5), "transfer_in", -diff, "Flous men sa7bi", db)

    # the 4 lines of "Ekher el 3amaliyet"
    tx(aw, today - timedelta(days=2) + timedelta(hours=11, minutes=15), "withdraw", -50_000, "Sa7b flous (cash)", db)
    mounir, mw = collector(ctx, "Mounir Gharbi", "Tunis", "22000006")
    mounir.referred_by_id = ahmed.id
    db.add(Referral(sponsor_id=ahmed.id, newcomer_id=mounir.id, type="individual", status="granted",
                    granted_at=today - timedelta(days=2) + timedelta(hours=14, minutes=20)))
    db.add(PointsLedger(user_id=ahmed.id, amount=50, reason="referral",
                        created_at=today - timedelta(days=2) + timedelta(hours=14, minutes=20)))
    db.add(PointsLedger(user_id=mounir.id, amount=20, reason="referral",
                        created_at=today - timedelta(days=2) + timedelta(hours=14, minutes=20)))
    tx(aw, today - timedelta(days=1) + timedelta(hours=17, minutes=30), "bill", -36_000, "Khlas factourat STEG", db)
    add_sale(ctx, ahmed, aw, tunis, today + timedelta(hours=10, minutes=24), {"plastic": 25},
             label="Bi3 plastique – Tunis Recycle")

    ahmed.insurance_opt_in = True
    goal.saved_millimes = 180_000  # 60 % of 300 DT
    aw.savings_millimes = 180_000

    db.add(ScoreSnapshot(user_id=ahmed.id, total=78, confidence=0.85, breakdown=[
        {"dim": "activity", "label": "Nachat montadhem", "weight": 35, "score": 29, "ok": True},
        {"dim": "income", "label": "Madakhil mestqarra", "weight": 0, "score": 0, "ok": True},
        {"dim": "wallet", "label": "Isti3mal behi lel wallet", "weight": 25, "score": 19, "ok": True},
        {"dim": "commitments", "label": "Ma 3andekch dyoun tawa", "weight": 15, "score": 11, "ok": True},
        {"dim": "reliability", "label": "Ventes m2akdin", "weight": 25, "score": 19, "ok": True},
    ], created_at=now))

    # ---------------- other collectors (6 governorates, light history) ----------------
    for i, (name, gov) in enumerate([("Sana Ferchichi", "Ariana"), ("Youssef Ben Amor", "Sousse"),
                                     ("Hamza Trabelsi", "Sfax"), ("Najet Hammami", "Nabeul"),
                                     ("Bilel Khelifi", "Bizerte")], start=1):
        u, w = collector(ctx, name, gov, f"2200000{i}")
        db.add(Card(code=f"B-{20000 + i}", user_id=u.id))
        for k in range(random.randint(6, 14)):
            when = now - timedelta(days=random.randint(1, 60), hours=random.randint(0, 8))
            add_sale(ctx, u, w, points[2] if gov == "Sfax" else points[k % 2], when,
                     {"plastic": round(random.uniform(5, 25), 1), "cardboard": round(random.uniform(0, 20), 1) or 1})
    db.add(Card(code="B-20006", user_id=mounir.id))

    # ---------------- back-office demo data (does not touch Ahmed's wallet) ----------------
    others = {u.full_name.split()[0]: u for u in db.query(User).filter(User.role == "collector")}
    for who, days in (("Ahmed", 20), ("Sana", 12), ("Youssef", 9), ("Hamza", 5), ("Najet", 3)):
        db.add(Consent(collector_id=others[who].id, partner_id=partner.id, scope="score",
                       granted_at=now - timedelta(days=days)))

    def flagged_sale(u: User, point: CollectionPoint, when: datetime, code: str, kg: float, score: float,
                     reasons: list[str], status: str = "open", note: str | None = None) -> None:
        amount = round(kg * PRICES[code])
        sale = Sale(client_uuid=str(uuid.uuid4()), point_id=point.id, created_by_user_id=point.owner_user_id,
                    status="flagged", payment_method="wallet", total_millimes=amount, risk_score=score,
                    risk_level="high", risk_reasons=reasons, created_at=when)
        db.add(sale)
        db.flush()
        db.add(SaleItem(sale_id=sale.id, material_id=ctx.mat[code].id, weight_g=int(kg * 1000),
                        price_per_kg_millimes=PRICES[code], amount_millimes=amount))
        db.add(SaleParticipant(sale_id=sale.id, collector_id=u.id, confirmed=True, confirmed_at=when,
                               confirm_method="pin"))
        db.add(FraudAlert(sale_id=sale.id, risk_score=score, risk_level="high", reasons=reasons,
                          model_version="rules-1+zlog-1", status=status, note=note, created_at=when))

    flagged_sale(others["Bilel"], tunis, now - timedelta(hours=3), "plastic", 450,
                 0.91, ["Plastique: 450 kg f bi3a we7da (> 300 kg)", "x12 el médiane mta3 el barbech",
                        "5 ventes lyoum f nafs el point"])
    flagged_sale(others["Youssef"], points[1], now - timedelta(days=1, hours=2), "metal", 320,
                 0.78, ["Canettes: 320 kg (> 300 kg)", "Prix ticket +35 % 3la tarif el point"], status="contested",
                 note="Jbet canettes men 3ors kbir f Sousse, 3andi taswira w chhoud.")

    # a collection point waiting for KYB verification
    o = User(role="point", full_name="Rania Bouzid", phone="72000004", pin_hash=hash_secret("4321"),
             governorate="Bizerte", referral_code="PT7004", created_at=now - timedelta(days=1))
    db.add(o)
    db.flush()
    pend = CollectionPoint(owner_user_id=o.id, name="Bizerte Green Point", governorate="Bizerte",
                           address="Route de Menzel Jemil", verified=False, documents_ok=True,
                           created_at=now - timedelta(days=1))
    db.add(pend)
    db.flush()
    for code, price in PRICES.items():
        db.add(PointPrice(point_id=pend.id, material_id=ctx.mat[code].id, price_millimes_per_kg=price))

    # partner portfolio: one repaid advance, one running
    db.add(Advance(user_id=others["Sana"].id, partner_id=partner.id, forecast_millimes=80_000,
                   amount_millimes=20_000, fee_millimes=400, remaining_millimes=0, status="repaid",
                   created_at=now - timedelta(days=40)))
    db.add(Advance(user_id=others["Hamza"].id, partner_id=partner.id, forecast_millimes=60_000,
                   amount_millimes=15_000, fee_millimes=300, remaining_millimes=6_300, status="active",
                   created_at=now - timedelta(days=6)))
    db.add(AuditLog(actor_id=puser.id, action="partner_decision", target_type="user", target_id=others["Sana"].id,
                    data={"decision": "approve", "amount": 300_000, "note": "Activité régulière, épargne OK",
                          "product": "Microcrédit individuel"}, created_at=now - timedelta(days=4)))

    db.add(Campaign(sponsor_name="Eau minérale Safia (démo)", governorate="Tunis",
                    title="Plastique: +50 no9at 3la kol 20 kg", bonus_points=50,
                    start=(today - timedelta(days=5)).date(), end=(today + timedelta(days=25)).date()))
    for act, actor, tt, tid in (("login", admin.id, None, None), ("point_verify", admin.id, "point", tunis.id),
                                ("consent_toggle", ahmed.id, "partner", partner.id)):
        db.add(AuditLog(actor_id=actor, action=act, target_type=tt, target_id=tid, created_at=now - timedelta(days=1)))

    # levels from points
    db.flush()
    for u in db.query(User).filter(User.role == "collector"):
        pts = sum(p.amount for p in db.query(PointsLedger).filter(PointsLedger.user_id == u.id))
        u.level = "gold" if pts >= 2000 else "silver" if pts >= 500 else "green"

    # real explainable scores for everyone except Ahmed (his snapshot matches the inspiration image)
    from app.services import scoring
    for u in db.query(User).filter(User.role == "collector", User.id != ahmed.id):
        scoring.snapshot(db, u)

    db.commit()
    print(f"Seed OK - Ahmed balance {aw.balance_millimes / 1000:.2f} DT, goal {goal.pct}%")
    db.close()


if __name__ == "__main__":
    main()
