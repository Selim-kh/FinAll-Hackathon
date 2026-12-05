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

from sqlalchemy import func, select

from app import models  # noqa: F401
from app.database import Base, SessionLocal, engine
from app.models import (Advance, AuditLog, Campaign, Card, CollectionPoint, Consent, EcoLedger, FraudAlert,
                        Material, Partner, PointPrice, PointsLedger, Referral, Sale, SaleItem, SaleParticipant,
                        SavingsGoal, ScoreSnapshot, User, Wallet, WalletTransaction)
from app.security import hash_secret
from app.services.accounts import WELCOME_POINTS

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
             kgs: dict[str, float], label: str | None = None, pay_after_days: float | None = None) -> int:
    """pay_after_days: None = paid at once · 3.5 = « nkhalles ba3d », paid 3.5 days later · -1 = still unpaid."""
    db = ctx.db
    later = pay_after_days is not None
    paid_at = None if pay_after_days == -1 else when + timedelta(days=pay_after_days or 0)
    if paid_at and paid_at > datetime.now():
        paid_at = None  # not paid yet
    sale = Sale(client_uuid=str(uuid.uuid4()), point_id=point.id, created_by_user_id=point.owner_user_id,
                channel="point", status="confirmed", payment_method="later" if later else "wallet",
                paid=paid_at is not None, paid_at=paid_at, risk_level="low",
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
    db.add(PointsLedger(user_id=user.id, amount=SALE_POINTS, reason="sale", ref_id=sale.id, created_at=when))
    if not paid_at:
        return 0  # the point still owes it: shown as a debt, no money in the wallet yet
    db.add(WalletTransaction(wallet_id=wallet.id, type="sale_credit", amount_millimes=total, ref_type="sale",
                             ref_id=sale.id, created_at=paid_at,
                             label=(label or f"Bi3 {ctx.mat[main].name_darija.lower()} – {point.name}")
                             + (" (khlas ba3d)" if later else "")))
    wallet.balance_millimes += total
    return total


def tx(wallet: Wallet, when: datetime, kind: str, amount: int, label: str, db) -> None:
    db.add(WalletTransaction(wallet_id=wallet.id, type=kind, amount_millimes=amount, label=label, created_at=when))
    wallet.balance_millimes += amount


_CODES: set[str] = set()


def unique_code(prefix: str) -> str:
    """Random demo referral code, never twice in one seed (UNIQUE column)."""
    while (c := f"{prefix}{random.randint(1000, 9999)}") in _CODES:
        pass
    _CODES.add(c)
    return c


def collector(ctx: Ctx, name: str, gov: str, phone: str | None, ref: str | None = None, photo: str | None = None,
              birth: date = date(1990, 5, 12)) -> tuple[User, Wallet]:
    db = ctx.db
    u = User(role="collector", full_name=name, phone=phone, pin_hash=ctx.pin_hash, governorate=gov,
             birth_date=birth, id_verified=True, referral_code=ref or unique_code("BR"),
             photo_path=photo, created_at=datetime.now() - timedelta(days=200))
    db.add(u)
    db.flush()
    w = Wallet(user_id=u.id)
    db.add(w)
    db.flush()
    return u, w


def point_account(db, owner: User, point: CollectionPoint, n: int, funded: int, when: datetime) -> None:
    """Collection points have a card (P-xxxxx), a business wallet and the welcome points too."""
    db.add(Card(code=f"P-{10000 + n}", user_id=owner.id, issued_by_point_id=point.id))
    w = Wallet(user_id=owner.id)
    db.add(w)
    db.flush()
    if funded:
        tx(w, when, "recharge", funded, "Recharge wallet point (virement simulé)", db)
    db.add(PointsLedger(user_id=owner.id, amount=WELCOME_POINTS, reason="welcome",
                        status="granted" if point.verified else "locked", created_at=when))


def main() -> None:
    _CODES.clear()
    _CODES.update({"PT7004", "BR5123"})  # fixed demo codes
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
                 referral_code=unique_code("PT"))
        db.add(o)
        db.flush()
        p = CollectionPoint(owner_user_id=o.id, name=name, governorate=gov, lat=lat, lng=lng, verified=True,
                            verified_by_admin_id=admin.id, documents_ok=True)
        db.add(p)
        db.flush()
        for code, price in PRICES.items():
            db.add(PointPrice(point_id=p.id, material_id=ctx.mat[code].id, price_millimes_per_kg=price))
        points.append(p)
        point_account(db, o, p, len(points), funded=2_000_000, when=now - timedelta(days=30))
    tunis = points[0]

    # ---------------- Ahmed: card only, 6 months of history ----------------
    ahmed, aw = collector(ctx, "Ahmed Ben Salah", "Tunis", None, ref="BR5123",
                          photo="/static/img/avatar-ahmed.svg", birth=date(1986, 3, 2))
    ahmed.collector_profile, ahmed.main_goal = "main", "equipment"
    db.add(Card(code="B-10452", user_id=ahmed.id, issued_by_point_id=tunis.id,
                created_at=now - timedelta(days=185)))
    goal = SavingsGoal(user_id=ahmed.id, title="Bech nechri 3arba jdida lel jam3", target_millimes=300_000,
                       saved_millimes=0, monthly_plan_millimes=30_000, created_at=now - timedelta(days=180), kind="cart")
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
    point_account(db, o, pend, 4, funded=0, when=now - timedelta(days=1))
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

    # ---------------- Grand Tunis: 3 more points with different payment habits ----------------
    rng = random.Random(7)  # own generator: does not change the numbers above
    extra = []
    for n, (name, gov, phone, owner, lat, lng, addr) in enumerate([
        ("Manouba Plast", "Manouba", "71000005", "Lotfi Ghanmi", 36.809, 10.098, "Cité Ennasr, Manouba"),
        ("Ben Arous Recyclage", "Ben Arous", "71000006", "Samir Dridi", 36.753, 10.228, "Zone industrielle"),
        ("La Marsa Eco", "Tunis", "71000007", "Nabil Haddad", 36.878, 10.325, "Route de la Corniche"),
    ], start=5):
        o = User(role="point", full_name=owner, phone=phone, pin_hash=hash_secret("4321"), governorate=gov,
                 referral_code=f"PT{7000 + n}", created_at=now - timedelta(days=200))
        db.add(o)
        db.flush()
        p = CollectionPoint(owner_user_id=o.id, name=name, governorate=gov, lat=lat, lng=lng, address=addr,
                            verified=True, verified_by_admin_id=admin.id, documents_ok=True,
                            created_at=now - timedelta(days=200))
        db.add(p)
        db.flush()
        bonus = {"Manouba Plast": 50, "Ben Arous Recyclage": 80, "La Marsa Eco": 120}[name]  # pays more per kg...
        for code, price in PRICES.items():
            db.add(PointPrice(point_id=p.id, material_id=ctx.mat[code].id, price_millimes_per_kg=price + bonus))
        point_account(db, o, p, n, funded=2_000_000, when=now - timedelta(days=200))
        extra.append(p)
    manouba, benarous, marsa = extra
    tunis.address, points[1].address = "Rue de Marseille, Tunis", "Cité Ettadhamen"

    def history(u, w, plan: list[tuple], days: int = 90, per_week: float = 3.0, cashout_fast: bool = False):
        """plan: [(point, weight, pay_mode)] — pay_mode: None at once · (a, b) paid a..b days later · 'debt' maybe never."""
        d = now - timedelta(days=days)
        while d < now - timedelta(hours=6):
            if rng.random() < per_week / 7 and d.weekday() != 6:
                p, _, mode = rng.choices(plan, weights=[x[1] for x in plan])[0]
                when = d.replace(hour=rng.randint(8, 17), minute=rng.randint(0, 59))
                delay = None
                if isinstance(mode, tuple):
                    delay = round(rng.uniform(*mode), 1)
                elif mode == "debt":
                    delay = -1 if rng.random() < 0.35 else round(rng.uniform(4, 15), 1)
                kgs = {"plastic": round(rng.uniform(8, 30), 1)}
                if rng.random() < 0.5:
                    kgs["cardboard"] = round(rng.uniform(10, 35), 1)
                if rng.random() < 0.3:
                    kgs["metal"] = round(rng.uniform(1, 5), 1)
                got = add_sale(ctx, u, w, p, when, kgs, pay_after_days=delay)
                if cashout_fast and got:  # takes everything out right away, every time
                    tx(w, when + timedelta(days=delay or 0, minutes=rng.randint(5, 40)), "withdraw", -got,
                       "Sa7b flous (cash)", db)
            d += timedelta(days=1)

    # Rim: regular, goes to 4 different points, saves -> best profile
    rim, rw = collector(ctx, "Rim Saidi", "Tunis", "22000011", birth=date(1992, 8, 20))
    db.add(Card(code="B-20011", user_id=rim.id, issued_by_point_id=manouba.id))
    rim.collector_profile, rim.main_goal, rim.heard_from = "main", "project", "point"
    history(rim, rw, [(tunis, 3, None), (manouba, 3, None), (points[1], 2, None), (benarous, 1, (1, 4))],
            per_week=4.5)
    rgoal = SavingsGoal(user_id=rim.id, title="Machine bech nkabbes el plastique", target_millimes=800_000,
                        saved_millimes=0, monthly_plan_millimes=60_000, created_at=now - timedelta(days=88), kind="other")
    db.add(rgoal)
    for k in range(3):
        when = now - timedelta(days=80 - 30 * k)
        tx(rw, when, "savings_in", -60_000, "Tawfir: machine", db)
        rgoal.saved_millimes += 60_000
        rw.savings_millimes += 60_000
    tx(rw, now - timedelta(days=12), "bill", -42_000, "Khlas factourat STEG", db)
    tx(rw, now - timedelta(days=5), "transfer_out", -20_000, "Flous l ommi", db)

    # Karim: one point only (La Marsa: pays more... but late, sometimes never)
    kar, kw = collector(ctx, "Karim Mejri", "Tunis", "22000012", birth=date(1979, 1, 9))
    db.add(Card(code="B-20012", user_id=kar.id, issued_by_point_id=marsa.id))
    kar.collector_profile, kar.main_goal, kar.heard_from = "extra", "debts", "friend"
    history(kar, kw, [(marsa, 1, "debt")], per_week=2.0)

    # Walid: sells a lot but takes every dinar out minutes later (no savings, no wallet use)
    wal, ww = collector(ctx, "Walid Jlassi", "Ariana", "22000013", birth=date(1995, 11, 30))
    db.add(Card(code="B-20013", user_id=wal.id, issued_by_point_id=points[1].id))
    wal.collector_profile, wal.main_goal, wal.heard_from = "main", "family", "facebook"
    history(wal, ww, [(points[1], 2, None), (marsa, 1, "debt")], per_week=4.0, cashout_fast=True)

    # Ben Arous pays « ba3d » 2-6 days later, Manouba pays at once: other collectors sell there too
    for u, w in ((others["Mounir"], db.scalar(select(Wallet).where(Wallet.user_id == others["Mounir"].id))),):
        history(u, w, [(benarous, 2, (2, 6)), (manouba, 1, None)], days=60, per_week=2.5)
    for nm, ph in (("Imed Gharsalli", "22000014"), ("Hela Mabrouk", "22000015")):
        u, w = collector(ctx, nm, "Ben Arous", ph)
        db.add(Card(code=f"B-2001{ph[-1]}", user_id=u.id, issued_by_point_id=benarous.id))
        u.collector_profile, u.main_goal = ("occasional", "health") if ph.endswith("4") else ("extra", "house")
        history(u, w, [(benarous, 3, (2, 6)), (manouba, 1, None), (marsa, 1, "debt")], days=75, per_week=3)
    db.flush()
    # a founded report against La Marsa (did not pay Karim)
    from app.models import Report
    unpaid = db.scalar(select(Sale.id).join(SaleParticipant).where(SaleParticipant.collector_id == kar.id,
                                                                   Sale.paid.is_(False)).order_by(Sale.id))
    db.add(Report(reporter_id=kar.id, target_id=marsa.owner_user_id, sale_id=unpaid, reason="not_paid",
                  message="9alli nkhallsek ba3d jem3a, w 3addet 3 jem3at.", status="founded", decided_by=admin.id,
                  decided_at=now - timedelta(days=3), points_cut=50, created_at=now - timedelta(days=6)))
    db.add(PointsLedger(user_id=marsa.owner_user_id, amount=-50, reason="report_sanction",
                        created_at=now - timedelta(days=3)))
    others = {u.full_name.split()[0]: u for u in db.query(User).filter(User.role == "collector")}

    # demo report (signalement) from the Tunis point about Bilel's suspicious sale
    from app.models import Report
    bil_sale = db.scalar(select(SaleParticipant.sale_id).where(SaleParticipant.collector_id == others["Bilel"].id)
                         .order_by(SaleParticipant.sale_id.desc()))
    db.add(Report(reporter_id=tunis.owner_user_id, target_id=others["Bilel"].id, sale_id=bil_sale,
                  reason="wrong_weight", message="Wazn el déclaration 3x akthar men elli wzenneh 9odemi.",
                  created_at=now - timedelta(hours=2)))

    # demo: Bilel used the SAME photo in two sales -> the admin sees it in « À surveiller »
    import imagehash
    from PIL import Image, ImageDraw

    from app.services.images import UPLOADS
    UPLOADS.mkdir(parents=True, exist_ok=True)
    from pathlib import Path
    src = sorted((Path(__file__).resolve().parent.parent / "data/downloads/trashnet/plastic").glob("*.jpg"))[:1]
    if src:
        img = Image.open(src[0]).convert("RGB")
    else:  # dataset not downloaded: a textured stand-in picture
        img = Image.new("RGB", (320, 240), (90, 140, 200))
        d = ImageDraw.Draw(img)
        for k in range(0, 320, 16):
            d.line((k, 0, 320 - k, 240), fill=(200, 220, 240), width=3)
    img.save(UPLOADS / "demo-reused.jpg", "JPEG", quality=85)
    ph = str(imagehash.phash(img))
    for sid in db.scalars(select(SaleParticipant.sale_id).where(SaleParticipant.collector_id == others["Bilel"].id)
                          .order_by(SaleParticipant.sale_id.desc()).limit(2)):
        item = db.scalar(select(SaleItem).where(SaleItem.sale_id == sid))
        item.photo_path, item.photo_hash = "/static/uploads/demo-reused.jpg", ph

    # cha9a9a deposits point to their jar (history per jar)
    db.flush()
    for g in db.query(SavingsGoal):
        w = db.scalar(select(Wallet).where(Wallet.user_id == g.user_id))
        for t in db.query(WalletTransaction).filter(WalletTransaction.wallet_id == w.id,
                                                    WalletTransaction.type == "savings_in"):
            t.ref_type, t.ref_id, t.label = "goal", g.id, f"Cha9a9a: {g.title}"

    # every collector got the 100 welcome points (granted: they already sold at least once)
    for u in db.query(User).filter(User.role == "collector"):
        db.add(PointsLedger(user_id=u.id, amount=WELCOME_POINTS, reason="welcome", status="granted",
                            created_at=u.created_at))

    # demo: a sale declared from the phone, waiting in the "Talabat" inbox of Tunis Recycle
    from app.services import sales as sales_svc
    sales_svc.declare(db, others["Sana"], tunis, [
        {"material_id": ctx.mat["plastic"].id, "kg": 18.0},
        {"material_id": ctx.mat["metal"].id, "kg": 4.5},
    ], note="Nji 3al 10h, jebt-hom m3a bent 3ammi.", lat=36.80, lng=10.18)

    # ratings "from time to time": ~1 sale in 4 rated by each side, a day after it; the last 4 days are left
    # unrated so the demo accounts get a fresh invitation on their dashboard
    from app.models import Rating
    from app.services.ratings import TAGS
    db.flush()
    rr = random.Random(11)
    point_stars = {tunis.id: (4, 5), manouba.id: (5, 5), benarous.id: (3, 4), marsa.id: (1, 3)}
    owner = {p.id: p.owner_user_id for p in db.query(CollectionPoint)}
    for s in db.query(Sale).filter(Sale.status == "confirmed", Sale.confirmed_at < now - timedelta(days=4)):
        c = s.participants[0].collector_id
        when = s.confirmed_at + timedelta(days=1)
        if rr.random() < 0.25 and s.point_id in point_stars:
            st = rr.randint(*point_stars[s.point_id])
            tags = TAGS["collector"][:3] if st >= 4 else TAGS["collector"][3:]
            db.add(Rating(sale_id=s.id, rater_id=c, target_id=owner[s.point_id], stars=st, created_at=when,
                          comment=" · ".join(rr.sample(tags, rr.randint(1, 2)))))
        if rr.random() < 0.25:
            st = rr.randint(2, 3) if c == others["Bilel"].id else rr.randint(4, 5)
            tags = TAGS["point"][:3] if st >= 4 else TAGS["point"][3:]
            db.add(Rating(sale_id=s.id, rater_id=owner[s.point_id], target_id=c, stars=st, created_at=when,
                          comment=" · ".join(rr.sample(tags, rr.randint(1, 2)))))

    # levels from points
    db.flush()
    for u in db.query(User).filter(User.role == "collector"):
        pts = sum(p.amount for p in db.query(PointsLedger).filter(PointsLedger.user_id == u.id))
        u.level = "gold" if pts >= 2000 else "silver" if pts >= 500 else "green"

    # real score history: replay compute() at the end of each past week (every query stops at that date),
    # with what happened that week as the reason — so the collector sees how his score was built
    from app.services import scoring
    db.flush()
    for u in db.query(User).filter(User.role == "collector"):
        w = db.scalar(select(Wallet).where(Wallet.user_id == u.id))
        prev = None
        for k in range(26, 0, -1):
            end = now - timedelta(weeks=k - 1) if k > 1 else now
            start = end - timedelta(weeks=1)
            n = db.scalar(select(func.count(Sale.id)).join(SaleParticipant).where(
                SaleParticipant.collector_id == u.id, Sale.status == "confirmed",
                Sale.confirmed_at > start, Sale.confirmed_at <= end))
            kinds = [t.type for t in db.query(WalletTransaction).filter(
                WalletTransaction.wallet_id == w.id, WalletTransaction.created_at > start,
                WalletTransaction.created_at <= end, WalletTransaction.type != "sale_credit")]
            bits = [f"{n} bi3a" if n else ""] + [f"{kinds.count(x)} {lbl}" for x, lbl in
                    (("bill", "factoura"), ("savings_in", "tawfir"), ("withdraw", "retrait"),
                     ("transfer_out", "transfert")) if kinds.count(x)]
            res = scoring.compute(db, u, end)
            if (prev is None and not res["total"]) or (prev is not None and res["total"] == prev and k > 1):
                continue
            scoring.snapshot(db, u, "Jem3a: " + (", ".join(b for b in bits if b) or "7atta nachat"), when=end)
            prev = res["total"]

    db.commit()
    print(f"Seed OK - Ahmed balance {aw.balance_millimes / 1000:.2f} DT, goal {goal.pct}%")
    db.close()


if __name__ == "__main__":
    main()
