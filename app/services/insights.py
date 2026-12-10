"""Coach, income forecast + advance (Tasbi9a), hotspots, governorate ranking, point score."""
import math
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (Advance, CollectionPoint, EcoLedger, Material, Partner, Sale, SaleItem, SaleParticipant,
                        SavingsGoal, User, WalletTransaction)
from app.services import audit
from app.services.scoring import collector_income
from app.services.wallet import get_wallet, post

# ------------------------------------------------------------------ coach

def coach(db: Session, user: User, goal: SavingsGoal | None) -> dict:
    income = collector_income(db, user.id, datetime.now() - timedelta(days=90))
    monthly = sum(a for _, a in income) / 3 if income else 0
    w = get_wallet(db, user)
    bills = db.scalar(select(func.coalesce(func.sum(-WalletTransaction.amount_millimes), 0))
                      .where(WalletTransaction.wallet_id == w.id, WalletTransaction.type == "bill",
                             WalletTransaction.created_at >= datetime.now() - timedelta(days=90))) / 3
    suggested = round(monthly * 0.12, -3) if monthly else 20_000
    installment = max(0, round((monthly - bills) * 0.3, -3))
    out = {"monthly": monthly, "bills": bills, "suggested": suggested, "installment": installment}
    if goal and goal.status == "active":
        left = goal.target_millimes - goal.saved_millimes
        plan = goal.monthly_plan_millimes or suggested or 1
        months = math.ceil(left / plan) if plan else None
        out.update(left=left, plan=plan, months=months)
        out["text"] = (f"Bech twesel l « {goal.title} » ({goal.target_millimes // 1000} DT), baqi {left / 1000:.0f} DT. "
                       f"Ken twaffer {plan / 1000:.0f} DT fel chhar, ba3d {months} chhour ykoun 3andek.")
    else:
        out["text"] = (f"Dakhlek ~{monthly / 1000:.0f} DT fel chhar. Ennsa7ek twaffer {suggested / 1000:.0f} DT "
                       "kol chhar (10–15 %). A5tar hadaf bech nwarrik wa9tech twesel.")
    if monthly:
        out["text"] += f" Ken t7eb crédit, el mensualité elli tnajjem t7ammelha ~{installment / 1000:.0f} DT."
    return out


# ------------------------------------------------------------------ forecast + advance

def weekly_series(db: Session, user_id: int, weeks: int = 12) -> list[int]:
    now = datetime.now()
    inc = collector_income(db, user_id, now - timedelta(weeks=weeks))
    s = [0] * weeks
    for w, a in inc:
        i = (now - w).days // 7
        if 0 <= i < weeks:
            s[weeks - 1 - i] += a
    return s


def forecast_next_week(db: Session, user_id: int) -> int:
    """Exponentially weighted mean × 0.9 (prudent). PLAN 5.4 'simple alternative'."""
    s = weekly_series(db, user_id)
    if not any(s):
        return 0
    alpha, ew = 0.35, s[0]
    for v in s[1:]:
        ew = alpha * v + (1 - alpha) * ew
    return int(ew * 0.9)


def advance_offer(db: Session, user: User) -> dict:
    active = db.scalar(select(Advance).where(Advance.user_id == user.id, Advance.status == "active"))
    first = db.scalar(select(func.min(Sale.confirmed_at)).join(SaleParticipant)
                      .where(SaleParticipant.collector_id == user.id, Sale.status == "confirmed"))
    history_days = (datetime.now() - first).days if first else 0
    forecast = forecast_next_week(db, user.id)
    amount = min(forecast // 4, 25_000)
    amount = amount - amount % 1000
    fee = round(amount * 0.02, -2)
    eligible = active is None and history_days >= 90 and amount >= 5_000
    why = None
    if active:
        why = "3andek avance en cours: we7da bark f nafs el wa9t."
    elif history_days < 90:
        why = f"Lezem 3 chhour historique (3andek {history_days // 30} chhar)."
    elif amount < 5_000:
        why = "Dakhlek el jem3a jeya sghir barcha tawa."
    partner = db.scalar(select(Partner).where(Partner.kind == "microfinance"))
    return {"eligible": eligible, "why": why, "forecast": forecast, "amount": amount, "fee": fee,
            "active": active, "partner": partner, "retain_pct": 20}


def accept_advance(db: Session, user: User) -> Advance:
    offer = advance_offer(db, user)
    if not offer["eligible"] or not offer["partner"]:
        raise ValueError(offer["why"] or "Ma famma 7atta offre.")
    adv = Advance(user_id=user.id, partner_id=offer["partner"].id, forecast_millimes=offer["forecast"],
                  amount_millimes=offer["amount"], fee_millimes=offer["fee"], retain_pct=20,
                  remaining_millimes=offer["amount"] + offer["fee"], status="active")
    db.add(adv)
    db.flush()
    post(db, get_wallet(db, user), "advance_in", offer["amount"], f"Tasbi9a men {offer['partner'].name}",
         "advance", adv.id)
    audit.log(db, "advance_accepted", actor_id=user.id, target_type="advance", target_id=adv.id,
              amount=offer["amount"])
    return adv


# ------------------------------------------------------------------ hotspots (aggregated, no tracking)

ZONES = [  # demo zones around Tunis (aggregated, ~500 m cells); dangerous zones excluded by admin list
    ("Marché central", 36.7985, 10.1800, {"cardboard": 3, "plastic": 2}, (6, 11)),
    ("Lafayette (9hawi)", 36.8150, 10.1790, {"plastic": 3, "metal": 2}, (16, 22)),
    ("Ettadhamen souk", 36.8380, 10.1010, {"plastic": 3, "cardboard": 2}, (8, 13)),
    ("Ennasr (restaurants)", 36.8580, 10.1630, {"cardboard": 2, "metal": 3}, (20, 24)),
    ("La Marsa (plage)", 36.8780, 10.3240, {"plastic": 3, "metal": 2}, (17, 21)),
    ("Bab Saadoun (salles de fête)", 36.8070, 10.1610, {"metal": 3, "glass": 2}, (22, 24)),
]


def hotspots(db: Session, material: str | None, hour: int | None) -> list[dict]:
    out = []
    for name, lat, lng, mats, (h1, h2) in ZONES:
        score = sum(mats.values()) if not material else mats.get(material, 0)
        if hour is not None and not (h1 <= hour < h2):
            score *= 0.4
        if score:
            out.append({"name": name, "lat": lat, "lng": lng, "score": round(score, 1),
                        "best": f"{h1:02d}h–{h2 % 24:02d}h", "mats": sorted(mats, key=mats.get, reverse=True)})
    for p in db.scalars(select(CollectionPoint).where(CollectionPoint.verified.is_(True))):
        if p.lat:
            out.append({"name": p.name, "lat": p.lat, "lng": p.lng, "score": 0, "point": True,
                        "best": p.governorate, "mats": []})
    return sorted(out, key=lambda z: -z["score"])


# ------------------------------------------------------------------ governorate challenge

def governorate_ranking(db: Session, month: str | None = None) -> list[dict]:
    """0.60 eco points per active collector + 0.25 material diversity (Shannon) + 0.15 progress."""
    month = month or datetime.now().strftime("%Y-%m")
    y, m = map(int, month.split("-"))
    prev = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
    rows = db.execute(select(EcoLedger.governorate, EcoLedger.month, EcoLedger.material_id,
                             func.sum(EcoLedger.eco_points), func.sum(EcoLedger.kg),
                             func.count(func.distinct(EcoLedger.user_id)))
                      .where(EcoLedger.month.in_((month, prev)))
                      .group_by(EcoLedger.governorate, EcoLedger.month, EcoLedger.material_id)).all()
    cur, last = defaultdict(lambda: {"pts": 0, "kg": 0.0, "mats": defaultdict(float)}), defaultdict(int)
    users = {g: db.scalar(select(func.count(func.distinct(EcoLedger.user_id)))
                          .where(EcoLedger.governorate == g, EcoLedger.month == month)) for g, *_ in rows}
    for g, mo, mat, pts, kg, _ in rows:
        if mo == month:
            cur[g]["pts"] += pts
            cur[g]["kg"] += kg
            cur[g]["mats"][mat] += kg
        else:
            last[g] += pts
    if not cur:
        return []
    per = {g: v["pts"] / max(1, users.get(g) or 1) for g, v in cur.items()}
    max_per = max(per.values()) or 1
    out = []
    for g, v in cur.items():
        tot = sum(v["mats"].values()) or 1
        shannon = -sum((k / tot) * math.log(k / tot) for k in v["mats"].values() if k)
        diversity = shannon / math.log(4)
        progress = min(1.0, max(0.0, (v["pts"] - last[g]) / last[g])) if last[g] else 0.5
        score = 0.60 * per[g] / max_per + 0.25 * diversity + 0.15 * progress
        out.append({"name": g, "score": round(score * 100, 1), "points": int(v["pts"]), "kg": round(v["kg"]),
                    "collectors": users.get(g) or 0, "diversity": round(diversity * 100),
                    "progress": round(progress * 100)})
    out.sort(key=lambda r: -r["score"])
    for i, r in enumerate(out, 1):
        r["rank"] = i
    return out


# ------------------------------------------------------------------ collection point stats + score

def point_stats(db: Session, point: CollectionPoint) -> dict:
    now = datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)

    def agg(since):
        r = db.execute(select(func.count(func.distinct(Sale.id)), func.coalesce(func.sum(SaleItem.weight_g), 0))
                       .join(SaleItem, SaleItem.sale_id == Sale.id)
                       .where(Sale.point_id == point.id, Sale.status == "confirmed", Sale.confirmed_at >= since)
                       ).one()
        dt = db.scalar(select(func.coalesce(func.sum(Sale.total_millimes), 0))
                       .where(Sale.point_id == point.id, Sale.status == "confirmed", Sale.confirmed_at >= since))
        return {"sales": r[0], "kg": r[1] / 1000, "dt": dt}

    month = agg(now - timedelta(days=30))
    active = db.scalar(select(func.count(func.distinct(SaleParticipant.collector_id))).join(Sale)
                       .where(Sale.point_id == point.id, Sale.status == "confirmed",
                              Sale.confirmed_at >= now - timedelta(days=30))) or 0
    by_mat = db.execute(select(Material.name_darija, func.sum(SaleItem.weight_g))
                        .join(SaleItem, SaleItem.material_id == Material.id).join(Sale, Sale.id == SaleItem.sale_id)
                        .where(Sale.point_id == point.id, Sale.status == "confirmed",
                               Sale.confirmed_at >= now - timedelta(days=30))
                        .group_by(Material.name_darija)).all()
    weeks = []
    for i in range(8, 0, -1):
        start, end = now - timedelta(weeks=i), now - timedelta(weeks=i - 1)
        weeks.append(db.scalar(select(func.coalesce(func.sum(Sale.total_millimes), 0))
                               .where(Sale.point_id == point.id, Sale.status == "confirmed",
                                      Sale.confirmed_at >= start, Sale.confirmed_at < end)))
    return {"today": agg(today), "month": month, "active": active, "by_mat": by_mat, "weeks": weeks}


# ------------------------------------------------------------------ "does this point pay well?" (collector view)

def km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = math.radians
    a = math.sin(r(lat2 - lat1) / 2) ** 2 + math.cos(r(lat1)) * math.cos(r(lat2)) * math.sin(r(lng2 - lng1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


WAIT_HOURS = 72  # a debt (« the collector agreed to wait ») must be paid within 72 h


def due_of(sale: Sale) -> datetime | None:
    """Deadline of an unpaid confirmed sale (older debts without a deadline get the same 72 h)."""
    if sale.due_at:
        return sale.due_at
    return sale.confirmed_at + timedelta(hours=WAIT_HOURS) if sale.confirmed_at else None


def pay_reputation(db: Session, point: CollectionPoint, days: int = 90) -> dict:
    """Facts only, from real sales of the last 90 days: paid at once? how late? debts? refusals? founded reports?"""
    from app.models import Report
    since = datetime.now() - timedelta(days=days)
    sales = db.scalars(select(Sale).where(Sale.point_id == point.id, Sale.created_at >= since,
                                          Sale.status.in_(("confirmed", "refused")))).all()
    conf = [s for s in sales if s.status == "confirmed"]
    instant = [s for s in conf if s.paid and s.paid_at and s.confirmed_at
               and (s.paid_at - s.confirmed_at).total_seconds() < 3600]
    late = [s for s in conf if s.paid and s.paid_at and s.confirmed_at and s not in instant]
    unpaid = [s for s in conf if not s.paid]
    instant_wallet = sum(1 for s in instant if s.payment_method == "wallet")
    instant_cash = len(instant) - instant_wallet
    overdue = [s for s in unpaid if due_of(s) and due_of(s) < datetime.now()]
    lost = db.scalar(select(func.count(Sale.id)).where(Sale.point_id == point.id, Sale.created_at >= since,
                                                       Sale.status == "cancelled", Sale.fallback == "elsewhere")) or 0
    delays = [(s.paid_at - s.confirmed_at).total_seconds() / 86400 for s in late]
    avg_delay = sum(delays) / len(delays) if delays else 0
    oldest_debt = max(((datetime.now() - s.confirmed_at).days for s in unpaid if s.confirmed_at), default=0)
    declared = [s for s in sales if s.channel == "phone"]
    refused = sum(1 for s in declared if s.status == "refused")
    founded = db.scalar(select(func.count(Report.id)).where(Report.target_id == point.owner_user_id,
                                                            Report.status == "founded")) or 0
    n = len(conf)
    instant_pct = len(instant) / n if n else 0
    # 5 stars, explainable: start from the share paid at once, then remove for debts, delays, reports
    stars = 5 * instant_pct + (3.6 * len(late) / n if n else 0)
    stars -= min(1.5, 0.5 * len(unpaid)) + min(1, avg_delay / 7) + min(1.5, 0.75 * founded)
    stars = max(0.0, min(5.0, stars)) if n >= 3 else None
    if stars is None:
        label, tone = "Jdid: ma famma chay barcha bech n7akmou", "muted"
    elif stars >= 4.2:
        label, tone = "Ykhalles fel wa9t", "good"
    elif stars >= 3:
        label, tone = "Ykhalles, ama sa3at yfakker", "mid"
    else:
        label, tone = "Rod belek: ykhalles b ta2khir", "bad"
    return {"n": n, "instant_pct": instant_pct, "late": len(late), "avg_delay_days": avg_delay,
            "unpaid": len(unpaid), "unpaid_dt": sum(s.total_millimes - (s.paid_millimes or 0) for s in unpaid),
            "oldest_debt_days": oldest_debt, "instant_wallet": instant_wallet, "instant_cash": instant_cash,
            "overdue": len(overdue), "overdue_dt": sum(s.total_millimes - (s.paid_millimes or 0) for s in overdue),
            "lost": lost,
            "declared": len(declared), "refused": refused, "reports": founded,
            "stars": round(stars, 1) if stars is not None else None, "label": label, "tone": tone}


GOV_CENTER = {"Tunis": (36.806, 10.181), "Ariana": (36.862, 10.195), "Ben Arous": (36.753, 10.218),
              "Manouba": (36.808, 10.097), "Sfax": (34.740, 10.760), "Sousse": (35.825, 10.636),
              "Bizerte": (37.274, 9.873), "Nabeul": (36.456, 10.737), "Monastir": (35.777, 10.826)}


def nearby_points(db: Session, lat: float | None, lng: float | None, governorate: str | None) -> list[dict]:
    from app.models import PointPrice
    if lat is None or lng is None:
        lat, lng = GOV_CENTER.get(governorate or "", GOV_CENTER["Tunis"])
    mats = {m.id: m for m in db.scalars(select(Material))}
    out = []
    for p in db.scalars(select(CollectionPoint).where(CollectionPoint.verified.is_(True))):
        prices = {mats[pp.material_id].code: pp.price_millimes_per_kg
                  for pp in db.scalars(select(PointPrice).where(PointPrice.point_id == p.id))}
        d = km(lat, lng, p.lat, p.lng) if p.lat and p.lng else None
        out.append({"point": p, "km": d, "prices": prices, "rep": pay_reputation(db, p)})
    out.sort(key=lambda x: (x["km"] is None, x["km"] or 0))
    return out


# ------------------------------------------------------------------ admin watch-list ("nothing slips by")

def duplicate_photos(db: Session, limit: int = 30) -> list[dict]:
    """Same (or almost the same) photo used in 2+ different sales: pHash distance <= REUSE_DISTANCE."""
    import imagehash

    from app.models import SaleItem
    from app.services.images import REUSE_DISTANCE
    rows = db.execute(select(SaleItem.sale_id, SaleItem.photo_hash, SaleItem.photo_path)
                      .where(SaleItem.photo_hash.is_not(None)).order_by(SaleItem.sale_id)).all()
    hashes = [(sid, imagehash.hex_to_hash(h), path) for sid, h, path in rows]
    groups, used = [], set()
    for i, (sid, h, path) in enumerate(hashes):
        if i in used:
            continue
        same = [(sid, path)]
        for j in range(i + 1, len(hashes)):
            sj, hj, pj = hashes[j]
            if j not in used and sj != sid and h - hj <= REUSE_DISTANCE:
                same.append((sj, pj))
                used.add(j)
        if len(same) > 1:
            sales = {s.id: s for s in db.scalars(select(Sale).where(Sale.id.in_([x[0] for x in same])))}
            people = {}
            for s in sales.values():
                for p in s.participants:
                    people.setdefault(p.collector_id, db.get(User, p.collector_id))
            groups.append({"photo": path, "sales": [sales[x[0]] for x in same if x[0] in sales],
                           "people": [u.full_name for u in people.values() if u]})
    return groups[:limit]


def idle_points(db: Session, days: int = 14) -> list[dict]:
    """Verified points nobody sold to for `days`+ days (or never), with the last sale date."""
    out = []
    for p in db.scalars(select(CollectionPoint).where(CollectionPoint.verified.is_(True))):
        last = db.scalar(select(func.max(Sale.confirmed_at)).where(Sale.point_id == p.id, Sale.status == "confirmed"))
        idle = (datetime.now() - last).days if last else None
        if idle is None or idle >= days:
            out.append({"point": p, "idle": idle, "last": last})
    return sorted(out, key=lambda x: -(x["idle"] or 9999))
