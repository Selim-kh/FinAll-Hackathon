"""Explainable collector score /100 (rules, no black box).

Weights (prototype, to validate with a partner): activity 35, wallet 25, reliability 25, commitments 15.
Missing data is "unknown", not negative: its weight is redistributed; confidence = known weight / 100.
Points, kg, eco score and referrals are NEVER inputs. The credit decision stays human, at the partner.
"""
import statistics
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Advance, FraudAlert, Report, Sale, SaleParticipant, ScoreSnapshot, User, Wallet, WalletTransaction

BENCH_MONTHLY_INCOME = 300_000  # millimes, local benchmark (illustrative)

# The score is not the same ruler for everybody: what we expect depends on what collecting means for the person
# (profile chosen at signup) and on what he is working for (main goal). Same data, different weights.
PROFILES = {
    "main": {"label": "Khedmti el asliya", "bench": 300_000,
             "w": {"activity": 35, "wallet": 25, "reliability": 25, "commitments": 15},
             "act": (0.35, 0.25, 0.25, 0.15),  # months active, regularity, income level, several points
             "why": "Dakhlek el asli: nchoufou 9bal kol chay el nachat el montadhem (35)."},
    "extra": {"label": "Dakhel zeyed", "bench": 150_000,
              "w": {"activity": 25, "wallet": 30, "reliability": 25, "commitments": 20},
              "act": (0.35, 0.20, 0.30, 0.15),
              "why": "Dakhel zeyed: el nachat ywazen a9al (25), tasyir el flous w el engagements akther."},
    "occasional": {"label": "Ki nal9a wa9t", "bench": 60_000,
                   "w": {"activity": 15, "wallet": 35, "reliability": 35, "commitments": 15},
                   "act": (0.40, 0.10, 0.30, 0.20),
                   "why": "Mara mara: ma n7asbouch 3la el régularité; el wallet w el fiabilité homa el preuve."},
}
# wallet sub-weights (bills paid, savings, buffer) by main goal
GOAL_WALLET = {
    "family": ((0.25, 0.45, 0.30), "Hadfek tawfir: el tawfir ywazen akther fel wallet."),
    "equipment": ((0.25, 0.45, 0.30), "Hadfek tawfir: el tawfir ywazen akther fel wallet."),
    "house": ((0.25, 0.45, 0.30), "Hadfek tawfir: el tawfir ywazen akther fel wallet."),
    "project": ((0.25, 0.45, 0.30), "Hadfek machrou3: el tawfir ywazen akther fel wallet."),
    "debts": ((0.45, 0.20, 0.35), "Hadfek tkhalles dyounek: khlas el factouret ywazen akther."),
    "health": ((0.35, 0.35, 0.30), "Hadfek sa77a: el cotisation assurance tet7seb tawfir."),
}
DEFAULT_WALLET = (0.35, 0.35, 0.30)


def profile_of(user: User) -> dict:
    p = PROFILES.get(user.collector_profile or "main", PROFILES["main"])
    wsub, wwhy = GOAL_WALLET.get(user.main_goal or "", (DEFAULT_WALLET, "Wallet: factouret, tawfir w rasid b nafs el wazn."))
    return {**p, "key": user.collector_profile or "main", "wallet_sub": wsub, "wallet_why": wwhy}

TIERS = [
    (1, "Identité", "Compte + awel bi3a m2akda", "Wallet, no9at"),
    (2, "Revenu documenté", "3 chhour nachat", "Attestation d'activité, micro-épargne, micro-assurance"),
    (3, "Prêt à être évalué", "6 chhour + trésorerie suivie", "Dossier microcrédit (individuel walla groupe)"),
    (4, "Formalisation", "Activité stable + documents", "Auto-entrepreneur, compte bancaire, financement akbar"),
]


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def collector_income(db: Session, user_id: int, since: datetime,
                     until: datetime | None = None) -> list[tuple[datetime, int]]:
    q = (select(Sale.confirmed_at, Sale.total_millimes, SaleParticipant.share_pct)
         .join(SaleParticipant, SaleParticipant.sale_id == Sale.id)
         .where(SaleParticipant.collector_id == user_id, Sale.status == "confirmed", Sale.confirmed_at >= since))
    if until:
        q = q.where(Sale.confirmed_at <= until)
    rows = db.execute(q).all()
    return [(when, total * share // 100) for when, total, share in rows if when]


REAL_GOAL_MIN = 20_000   # a cha9a9a of at least 20 DT ...
REAL_GOAL_DAYS = 30      # ... kept at least 30 days is a real saving, even after it is opened at the goal


def is_real_goal(goal, when: datetime) -> bool:
    return bool(goal) and goal.target_millimes >= REAL_GOAL_MIN and (when - goal.created_at).days >= REAL_GOAL_DAYS


def net_savings(db: Session, txs) -> int:
    """Money put in cha9a9at MINUS money taken out, so that filling and emptying a small jar again and again
    proves nothing. A real goal (>= 20 DT, kept >= 30 days) that is opened once reached stays a proof."""
    from app.models import SavingsGoal
    saved = sum(-t.amount_millimes for t in txs if t.type == "savings_in")
    for t in txs:
        if t.type == "savings_out" and not (t.ref_type == "goal" and is_real_goal(db.get(SavingsGoal, t.ref_id),
                                                                                   t.created_at)):
            saved -= t.amount_millimes
    return max(0, saved)


def fast_cashout_ratio(txs) -> float:
    """Share of sale credits taken out (>= 90 %) within 60 minutes. Withdrawing is normal; doing it every single
    time, minutes after being paid, makes the wallet a pass-through: weaker proof of saving."""
    credits = [t for t in txs if t.type == "sale_credit"]
    if len(credits) < 5:
        return 0.0
    outs = [t for t in txs if t.type in ("withdraw", "transfer_out")]
    fast = sum(1 for c in credits if any(0 <= (o.created_at - c.created_at).total_seconds() <= 3600
                                         and -o.amount_millimes >= 0.9 * c.amount_millimes for o in outs))
    return fast / len(credits)


def compute(db: Session, user: User, now: datetime | None = None) -> dict:
    """Score as it was at `now` (default: today): every query stops at `now`, so the history is replayable."""
    now = now or datetime.now()
    six = now - timedelta(days=183)
    prof = profile_of(user)
    W = prof["w"]
    income = collector_income(db, user.id, six, now)
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
    dims = []

    # ---- activity (35)
    if income:
        months = {(w.year, w.month) for w, _ in income}
        active = min(6, len(months))
        weeks = defaultdict(int)
        for w, amt in income:
            if w >= now - timedelta(weeks=12):
                weeks[(now - w).days // 7] += amt
        series = [weeks.get(i, 0) for i in range(12)]
        mean = statistics.mean(series)
        cv = statistics.pstdev(series) / mean if mean else 1
        monthly = sum(a for _, a in income) / max(1, active)
        sub = [active / 6, _clamp(1 - cv), _clamp(monthly / prof["bench"])]
        # several collection points = real, verifiable activity (harder to fake with one friendly point)
        n_points = db.scalar(select(func.count(func.distinct(Sale.point_id))).join(SaleParticipant)
                             .where(SaleParticipant.collector_id == user.id, Sale.status == "confirmed",
                                    Sale.confirmed_at >= now - timedelta(days=90), Sale.confirmed_at <= now)) or 0
        a = prof["act"]
        pct = a[0] * sub[0] + a[1] * sub[1] + a[2] * sub[2] + a[3] * _clamp(n_points / 3)
        reasons = [f"{active} chhour actifs men 6", f"Dakhel chahri ~{monthly / 1000:.0f} DT (référence profil: {prof['bench'] // 1000} DT)",
                   f"Régularité: {sub[1]:.0%}", f"Bi3 f {n_points} point(s) de collecte (90 j)"]
        tips = [] if active >= 6 else ["Bi3 kol chhar bech el nachat ykoun montadhem"]
        if n_points < 2:
            tips.append("Bi3 f akther men point we7ed: el nachat yetwathe9 akther")
        if sub[1] < 0.6:
            tips.append("Ventes kol jem3a a7sen men barcha f marra we7da")
        ok = pct >= 0.6
        dims.append({"dim": "activity", "title": "Nachat économique", "weight": W["activity"], "pct": pct, "known": True,
                     "label": "Nachat montadhem" if ok else "Nachat mazel ytla3", "ok": ok,
                     "reasons": reasons, "tips": tips})
        dims.append({"dim": "income", "title": "", "weight": 0, "pct": sub[2], "known": True,
                     "label": "Madakhil mestqarra" if sub[1] >= 0.5 else "Madakhil tetbaddel", "ok": sub[1] >= 0.5,
                     "reasons": [], "tips": []})
    else:
        dims.append({"dim": "activity", "title": "Nachat économique", "weight": W["activity"], "pct": 0, "known": False,
                     "label": "Awel bi3a m2akda", "ok": False, "reasons": ["Ma famma 7atta bi3a m2akda"],
                     "tips": ["Bi3 3and point de collecte partenaire"]})

    # ---- wallet management (25)
    txs = []
    if wallet:
        txs = db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == wallet.id,
                                                         WalletTransaction.created_at >= six,
                                                         WalletTransaction.created_at <= now)).all()
        later = db.scalar(select(func.coalesce(func.sum(WalletTransaction.amount_millimes), 0))
                          .where(WalletTransaction.wallet_id == wallet.id, WalletTransaction.created_at > now))
    # only what the person DOES with the money proves management (bills, savings, top-ups, withdrawals,
    # transfers sent). Money received (sale credit, transfer from someone) and fees prove nothing.
    PASSIVE = ("sale_credit", "transfer_in", "fee", "wait_bonus")
    own = [t for t in txs if t.type not in PASSIVE]
    if own:
        bills = sum(1 for t in txs if t.type == "bill" and t.created_at >= now - timedelta(days=95))
        saved = net_savings(db, txs)
        if user.main_goal == "health":  # insurance contributions are saving for this goal
            saved += sum(-t.amount_millimes for t in txs if t.type == "insurance")
        inc = sum(a for _, a in income) or 1
        saved = min(saved, sum(a for _, a in income))  # savings count against EARNED income, not gifts
        buffer_ok = (wallet.balance_millimes - later) > 0  # balance as it was at `now`
        sub = [_clamp(bills / 3), _clamp((saved / inc) / 0.10), 1.0 if buffer_ok else 0.4]
        ws = prof["wallet_sub"]
        pct = ws[0] * sub[0] + ws[1] * sub[1] + ws[2] * sub[2]
        fast = fast_cashout_ratio(txs)
        if fast > 0.5:  # money in, everything out within the hour, again and again
            pct *= 1 - 0.4 * fast
        ok = pct >= 0.6
        tips = []
        if sub[0] < 1:
            tips.append("Khalles factouretek bel wallet: tzid preuve")
        if sub[1] < 1:
            tips.append("Waffer 10 % men dakhlek l hadfek")
        if fast > 0.5:
            tips.append("Khalli chwaya flous fel wallet 9bal ma tos7ob: wallet fera8 dima = score yahbet")
        dims.append({"dim": "wallet", "title": "Tasyir el wallet", "weight": W["wallet"], "pct": pct, "known": True,
                     "label": "Isti3mal behi lel wallet" if ok else "Wallet: tnajjem t7assen", "ok": ok,
                     "reasons": [f"{bills} factouret khlasthom (3 chhour)", f"Tawfir: {saved / 1000:.0f} DT",
                                 f"Flous tetsa7eb fi sa3a: {fast:.0%} mel ventes"], "tips": tips})
    else:
        dims.append({"dim": "wallet", "title": "Tasyir el wallet", "weight": W["wallet"], "pct": 0, "known": False,
                     "label": "Esta3mel el wallet", "ok": False, "reasons": ["Inconnu: ma famma 7atta 3amaliya"],
                     "tips": ["Khalles factoura walla waffer bel wallet"]})

    # ---- reliability (25)
    parts = db.execute(select(Sale.status).join(SaleParticipant)
                       .where(SaleParticipant.collector_id == user.id, Sale.created_at >= six,
                              Sale.created_at <= now)).scalars().all()
    decided = [s for s in parts if s in ("confirmed", "flagged", "rejected")]
    if decided:
        confirmed = sum(1 for s in decided if s == "confirmed")
        rejected = sum(1 for s in decided if s == "rejected")
        frauds = db.scalar(select(FraudAlert.id).join(Sale, Sale.id == FraudAlert.sale_id)
                           .join(SaleParticipant, SaleParticipant.sale_id == Sale.id)
                           .where(SaleParticipant.collector_id == user.id, FraudAlert.status == "rejected").limit(1))
        founded = db.scalar(select(func.count(Report.id)).where(Report.target_id == user.id,
                                                                Report.status == "founded",
                                                                Report.decided_at <= now)) or 0
        pct = _clamp(confirmed / len(decided) - 0.15 * rejected - (0.2 if frauds else 0) - 0.1 * founded)
        ok = pct >= 0.8
        dims.append({"dim": "reliability", "title": "Fiabilité", "weight": W["reliability"], "pct": pct, "known": True,
                     "label": "Ventes m2akdin" if ok else "Fiabilité à vérifier", "ok": ok,
                     "reasons": [f"{confirmed}/{len(decided)} ventes m2akdin", f"{rejected} rejetées"]
                     + ([f"{founded} signalement(s) fondé(s)"] if founded else []),
                     "tips": [] if ok else ["Akked kol bi3a bel PIN"]})
    else:
        dims.append({"dim": "reliability", "title": "Fiabilité", "weight": W["reliability"], "pct": 0, "known": False,
                     "label": "Akked ventes", "ok": False, "reasons": ["Inconnu"], "tips": []})

    # ---- commitments (15)
    advances = db.scalars(select(Advance).where(Advance.user_id == user.id, Advance.created_at <= now)).all()
    active_adv = [a for a in advances if a.status == "active"]
    if any(a.status in ("repaid", "late", "active") for a in advances):
        repaid = sum(1 for a in advances if a.status == "repaid")
        late = sum(1 for a in advances if a.status == "late")
        pct = _clamp(0.6 + 0.2 * repaid - 0.4 * late - (0.1 if active_adv else 0))
        ok = not active_adv and not late
        dims.append({"dim": "commitments", "title": "Engagements", "weight": W["commitments"], "pct": pct, "known": True,
                     "label": "Ma 3andekch dyoun tawa" if ok else "Avance en cours", "ok": ok,
                     "reasons": [f"{repaid} avances rajja3tha", f"{len(active_adv)} en cours"], "tips": []})
    else:
        dims.append({"dim": "commitments", "title": "Engagements", "weight": W["commitments"], "pct": 0, "known": False,
                     "label": "Ma 3andekch dyoun tawa", "ok": True,
                     "reasons": ["Inconnu: 7atta crédit — mouch négatif"], "tips": []})

    known_w = sum(d["weight"] for d in dims if d["known"])
    raw = 100 * sum(d["pct"] * d["weight"] for d in dims if d["known"]) / known_w if known_w else 0
    # little data -> stay near the middle (50): a few perfect weeks must not look like a long track record.
    # Full trust from 85 % of the weight known (activity + wallet + reliability).
    shrink = min(1.0, (known_w / 100) / 0.85)
    total = round(50 + (raw - 50) * shrink) if known_w else 0
    for d in dims:
        d["points"] = round(d["pct"] * d["weight"]) if d["known"] else None

    active_months = len({(w.year, w.month) for w, _ in income})
    tier = 0
    if income:
        tier = 1
    if active_months >= 3:
        tier = 2
    if active_months >= 6 and any(d["dim"] == "wallet" and d["known"] for d in dims):
        tier = 3
    if tier == 3 and total >= 70 and user.id_verified:
        tier = 4
    return {"total": total, "raw": round(raw), "shrink": round(shrink, 2), "confidence": round(known_w / 100, 2),
            "breakdown": dims, "tier": tier, "active_months": active_months, "profile": prof}


def confidence_label(c: float) -> str:
    return "Forte" if c >= 0.85 else "Moyenne" if c >= 0.5 else "Faible"


def snapshot(db: Session, user: User, reason: str = "", when: datetime | None = None) -> ScoreSnapshot:
    res = compute(db, user, when)
    snap = ScoreSnapshot(user_id=user.id, total=res["total"], confidence=res["confidence"],
                         breakdown=res["breakdown"], reason=reason[:80] or None)
    if when:
        snap.created_at = when
    db.add(snap)
    return snap


def record(db: Session, user: User, reason: str) -> ScoreSnapshot | None:
    """After an event that can move the score (sale, bill, saving, withdrawal, report): keep a snapshot
    only when the number actually changed, with the event that changed it."""
    if user.role != "collector":
        return None
    db.flush()
    prev = latest(db, user.id)
    res = compute(db, user)
    if prev and prev.total == res["total"]:
        return None
    snap = ScoreSnapshot(user_id=user.id, total=res["total"], confidence=res["confidence"],
                         breakdown=res["breakdown"], reason=reason[:80])
    db.add(snap)
    return snap


def history(db: Session, user_id: int, limit: int = 40) -> list[dict]:
    """Snapshots oldest -> newest with the change vs the previous one, per axis too."""
    snaps = db.scalars(select(ScoreSnapshot).where(ScoreSnapshot.user_id == user_id)
                       .order_by(ScoreSnapshot.created_at.desc(), ScoreSnapshot.id.desc()).limit(limit)).all()[::-1]
    out, prev = [], None
    for s in snaps:
        axes = {d["dim"]: d.get("points") for d in (s.breakdown or []) if d.get("weight")}
        moved = []
        if prev:
            for k, v in axes.items():
                p = prev["axes"].get(k)
                if v is not None and p is not None and v != p:
                    moved.append((k, v - p))
        # an axis that was "unknown" and now has data: it starts to count (confidence goes up), which can
        # move the total either way — say it instead of showing an unexplained drop
        new = [k for k, v in axes.items() if v is not None and prev and prev["axes"].get(k) is None]
        row = {"at": s.created_at, "total": s.total, "delta": s.total - prev["total"] if prev else None,
               "reason": s.reason, "axes": axes, "moved": moved, "new": new, "confidence": s.confidence}
        out.append(row)
        prev = row
    return out


def latest(db: Session, user_id: int) -> ScoreSnapshot | None:
    return db.scalar(select(ScoreSnapshot).where(ScoreSnapshot.user_id == user_id)
                     .order_by(ScoreSnapshot.created_at.desc(), ScoreSnapshot.id.desc()))


# ================================================================== collection point score
POINT_WEIGHTS = {"pay": 35, "trust": 25, "ratings": 15, "loyalty": 15, "activity": 10}
CASH_WEIGHT = 0.7      # paid at once in cash counts 70 % of paid at once by wallet (cash cannot be checked)
OVERDUE_PAY = 0.15     # each debt past its deadline: −15 % on Khlas
OVERDUE_TRUST = 0.10   # ... and −10 % on Thi9a
LOST_TRUST = 0.05      # each collector who left because the point's wallet was empty: −5 % on Thi9a
WAIT_LABEL = "délai 72 h"


def point_score(db: Session, point, now: datetime | None = None) -> dict:
    """Score /100 of a collection point, from facts (90 days). Shown to the point (how to improve), to the admin
    (who to watch) and summed up to collectors in « Win nbi3? ». Same rules as collectors: unknown != bad."""
    from app.models import Rating
    from app.services.insights import pay_reputation
    now = now or datetime.now()
    rep = pay_reputation(db, point)
    dims = []
    # pay (35): paid at once (wallet counts fully, cash 70 %: it cannot be checked), delays, debts, overdue debts
    if rep["n"] >= 3:
        instant = (rep["instant_wallet"] + CASH_WEIGHT * rep["instant_cash"]) / rep["n"]
        pct = _clamp(0.6 * instant + 0.25 * (1 - min(1, rep["avg_delay_days"] / 7))
                     + 0.15 * (1 - min(1, rep["unpaid"] / 5)) - OVERDUE_PAY * rep["overdue"])
        tip = ""
        if rep["overdue"]:
            tip = (f"{rep['overdue']} dette(s) fet délai-ha: kol wa7da −15 % 3al Khlas w −10 % 3al Thi9a. "
                   "Recharge el wallet: el dyoun yetkhalsou automatiquement.")
        elif pct < 0.8:
            tip = "Khalles fel blasa bel wallet: howa akthar 7aja tjib el barbecha (cash ywazen 70 % bark)."
        dims.append(("pay", "Khlas", True, pct, [f"{rep['instant_wallet']} wallet fel blasa · "
                     f"{rep['instant_cash']} cash fel blasa (cash = 70 %)",
                     f"ta2khir moyen {rep['avg_delay_days']:.1f} j", f"{rep['unpaid']} bi3a ma tkhalsetch",
                     f"{rep['overdue']} fet el délai ({WAIT_LABEL})"], tip))
    else:
        dims.append(("pay", "Khlas", False, 0, ["Mazel < 3 ventes"], ""))
    # trust (25): founded reports, refused declarations
    refused_ratio = rep["refused"] / rep["declared"] if rep["declared"] else 0
    pct = _clamp(1 - 0.25 * rep["reports"] - 0.5 * max(0, refused_ratio - 0.2)
                 - OVERDUE_TRUST * rep["overdue"] - LOST_TRUST * rep["lost"])
    dims.append(("trust", "Thi9a", True, pct, [f"{rep['reports']} signalement(s) fondé(s)",
                 f"{rep['refused']}/{rep['declared']} déclarations refusées",
                 f"{rep['overdue']} dette(s) fet el délai",
                 f"{rep['lost']} barbech mchaw l point ekher (rasid ma ykaffich)"],
                 "Signalement fondé = −25 % 3al axe hedha." if rep["reports"] else
                 "Barbecha mchaw 3la khater wallet fera8: khalli rasid kafi." if rep["lost"] else ""))
    # ratings (15): what collectors say (only from 3 ratings)
    stars = db.execute(select(func.avg(Rating.stars), func.count(Rating.id))
                       .where(Rating.target_id == point.owner_user_id, Rating.stars > 0)).one()
    if stars[1] >= 3:
        dims.append(("ratings", "Ta9yim el barbecha", True, _clamp((stars[0] - 1) / 4),
                     [f"{stars[0]:.1f}/5 men {stars[1]} barbech"], ""))
    else:
        dims.append(("ratings", "Ta9yim el barbecha", False, 0, ["Mazel < 3 ta9yimat"], ""))
    # loyalty (15): collectors who come back (>= 3 sales in 90 days) — a point people return to
    per = db.execute(select(SaleParticipant.collector_id, func.count(Sale.id)).join(Sale)
                     .where(Sale.point_id == point.id, Sale.status == "confirmed",
                            Sale.confirmed_at >= now - timedelta(days=90))
                     .group_by(SaleParticipant.collector_id)).all()
    if per:
        loyal = sum(1 for _, n in per if n >= 3)
        dims.append(("loyalty", "Fidélité", True, _clamp(loyal / len(per) / 0.6),
                     [f"{loyal}/{len(per)} barbech yarja3ou (≥ 3 ventes / 90 j)"],
                     "Barbecha ma yarja3ouch: chouf el prix w el khlas." if loyal / len(per) < 0.3 else ""))
    else:
        dims.append(("loyalty", "Fidélité", False, 0, ["Ma famma 7atta barbech"], ""))
    # activity (10): sales in the last 30 days; a point nobody visits any more is flagged to the admin
    last = db.scalar(select(func.max(Sale.confirmed_at)).where(Sale.point_id == point.id, Sale.status == "confirmed"))
    n30 = db.scalar(select(func.count(Sale.id)).where(Sale.point_id == point.id, Sale.status == "confirmed",
                                                      Sale.confirmed_at >= now - timedelta(days=30))) or 0
    idle = (now - last).days if last else None
    dims.append(("activity", "Nachat", True, _clamp(n30 / 20),
                 [f"{n30} ventes (30 j)", f"akher bi3a: {'—' if idle is None else str(idle) + ' j'}"],
                 "7atta 7ad ja men 14 jour: barbecha m3a points lo5rin?" if idle is None or idle >= 14 else ""))
    known = [d for d in dims if d[2]]
    kw = sum(POINT_WEIGHTS[d[0]] for d in known)
    raw = 100 * sum(d[3] * POINT_WEIGHTS[d[0]] for d in known) / kw if kw else 0
    total = round(50 + (raw - 50) * min(1.0, (kw / 100) / 0.85)) if kw else 0  # little data -> near 50
    return {"total": total, "confidence": round(kw / 100, 2), "idle_days": idle, "sales_30": n30, "rep": rep,
            "dims": [{"dim": d[0], "title": d[1], "known": d[2], "pct": d[3], "weight": POINT_WEIGHTS[d[0]],
                      "points": round(d[3] * POINT_WEIGHTS[d[0]]) if d[2] else None, "reasons": d[4], "tip": d[5]}
                     for d in dims]}


def record_point(db: Session, point, reason: str) -> ScoreSnapshot:
    """Every event of a collection point is kept in its score history WITH its reason, even when the number
    does not move: the point must see why (a penalty, a debt paid late, a lost collector...)."""
    db.flush()
    res = point_score(db, point)
    snap = ScoreSnapshot(user_id=point.owner_user_id, total=res["total"], confidence=res["confidence"],
                         breakdown=[{"dim": d["dim"], "title": d["title"], "weight": d["weight"],
                                     "points": d["points"], "known": d["known"]} for d in res["dims"]],
                         reason=reason[:80])
    db.add(snap)
    return snap
