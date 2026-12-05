"""Explainable collector score /100 (rules, no black box).

Weights (prototype, to validate with a partner): activity 35, wallet 25, reliability 25, commitments 15.
Missing data is "unknown", not negative: its weight is redistributed; confidence = known weight / 100.
Points, kg, eco score and referrals are NEVER inputs. The credit decision stays human, at the partner.
"""
import statistics
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Advance, FraudAlert, Sale, SaleParticipant, ScoreSnapshot, User, Wallet, WalletTransaction

BENCH_MONTHLY_INCOME = 300_000  # millimes, local benchmark (illustrative)

TIERS = [
    (1, "Identité", "Compte + awel bi3a m2akda", "Wallet, no9at"),
    (2, "Revenu documenté", "3 chhour nachat", "Attestation d'activité, micro-épargne, micro-assurance"),
    (3, "Prêt à être évalué", "6 chhour + trésorerie suivie", "Dossier microcrédit (individuel walla groupe)"),
    (4, "Formalisation", "Activité stable + documents", "Auto-entrepreneur, compte bancaire, financement akbar"),
]


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def collector_income(db: Session, user_id: int, since: datetime) -> list[tuple[datetime, int]]:
    rows = db.execute(
        select(Sale.confirmed_at, Sale.total_millimes, SaleParticipant.share_pct)
        .join(SaleParticipant, SaleParticipant.sale_id == Sale.id)
        .where(SaleParticipant.collector_id == user_id, Sale.status == "confirmed", Sale.confirmed_at >= since)
    ).all()
    return [(when, total * share // 100) for when, total, share in rows if when]


def compute(db: Session, user: User, now: datetime | None = None) -> dict:
    now = now or datetime.now()
    six = now - timedelta(days=183)
    income = collector_income(db, user.id, six)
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
        sub = [active / 6, _clamp(1 - cv), _clamp(monthly / BENCH_MONTHLY_INCOME)]
        pct = 0.4 * sub[0] + 0.3 * sub[1] + 0.3 * sub[2]
        reasons = [f"{active} chhour actifs men 6", f"Dakhel chahri ~{monthly / 1000:.0f} DT (vérifié)",
                   f"Régularité: {sub[1]:.0%}"]
        tips = [] if active >= 6 else ["Bi3 kol chhar bech el nachat ykoun montadhem"]
        if sub[1] < 0.6:
            tips.append("Ventes kol jem3a a7sen men barcha f marra we7da")
        ok = pct >= 0.6
        dims.append({"dim": "activity", "title": "Nachat économique", "weight": 35, "pct": pct, "known": True,
                     "label": "Nachat montadhem" if ok else "Nachat mazel ytla3", "ok": ok,
                     "reasons": reasons, "tips": tips})
        dims.append({"dim": "income", "title": "", "weight": 0, "pct": sub[2], "known": True,
                     "label": "Madakhil mestqarra" if sub[1] >= 0.5 else "Madakhil tetbaddel", "ok": sub[1] >= 0.5,
                     "reasons": [], "tips": []})
    else:
        dims.append({"dim": "activity", "title": "Nachat économique", "weight": 35, "pct": 0, "known": False,
                     "label": "Awel bi3a m2akda", "ok": False, "reasons": ["Ma famma 7atta bi3a m2akda"],
                     "tips": ["Bi3 3and point de collecte partenaire"]})

    # ---- wallet management (25)
    txs = []
    if wallet:
        txs = db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == wallet.id,
                                                         WalletTransaction.created_at >= six)).all()
    non_sale = [t for t in txs if t.type != "sale_credit"]
    if non_sale:
        bills = sum(1 for t in txs if t.type == "bill" and t.created_at >= now - timedelta(days=95))
        saved = sum(-t.amount_millimes for t in txs if t.type == "savings_in")
        inc = sum(a for _, a in income) or 1
        buffer_ok = (wallet.balance_millimes if wallet else 0) > 0
        sub = [_clamp(bills / 3), _clamp((saved / inc) / 0.10), 1.0 if buffer_ok else 0.4]
        pct = 0.35 * sub[0] + 0.35 * sub[1] + 0.30 * sub[2]
        ok = pct >= 0.6
        tips = []
        if sub[0] < 1:
            tips.append("Khalles factouretek bel wallet: tzid preuve")
        if sub[1] < 1:
            tips.append("Waffer 10 % men dakhlek l hadfek")
        dims.append({"dim": "wallet", "title": "Tasyir el wallet", "weight": 25, "pct": pct, "known": True,
                     "label": "Isti3mal behi lel wallet" if ok else "Wallet: tnajjem t7assen", "ok": ok,
                     "reasons": [f"{bills} factouret khlasthom (3 chhour)", f"Tawfir: {saved / 1000:.0f} DT",
                                 "Os7ob el kol marra we7da mouch pénalisé"], "tips": tips})
    else:
        dims.append({"dim": "wallet", "title": "Tasyir el wallet", "weight": 25, "pct": 0, "known": False,
                     "label": "Esta3mel el wallet", "ok": False, "reasons": ["Inconnu: ma famma 7atta 3amaliya"],
                     "tips": ["Khalles factoura walla waffer bel wallet"]})

    # ---- reliability (25)
    parts = db.execute(select(Sale.status).join(SaleParticipant)
                       .where(SaleParticipant.collector_id == user.id, Sale.created_at >= six)).scalars().all()
    decided = [s for s in parts if s in ("confirmed", "flagged", "rejected")]
    if decided:
        confirmed = sum(1 for s in decided if s == "confirmed")
        rejected = sum(1 for s in decided if s == "rejected")
        frauds = db.scalar(select(FraudAlert.id).join(Sale, Sale.id == FraudAlert.sale_id)
                           .join(SaleParticipant, SaleParticipant.sale_id == Sale.id)
                           .where(SaleParticipant.collector_id == user.id, FraudAlert.status == "rejected").limit(1))
        pct = _clamp(confirmed / len(decided) - 0.15 * rejected - (0.2 if frauds else 0))
        ok = pct >= 0.8
        dims.append({"dim": "reliability", "title": "Fiabilité", "weight": 25, "pct": pct, "known": True,
                     "label": "Ventes m2akdin" if ok else "Fiabilité à vérifier", "ok": ok,
                     "reasons": [f"{confirmed}/{len(decided)} ventes m2akdin", f"{rejected} rejetées"],
                     "tips": [] if ok else ["Akked kol bi3a bel PIN"]})
    else:
        dims.append({"dim": "reliability", "title": "Fiabilité", "weight": 25, "pct": 0, "known": False,
                     "label": "Akked ventes", "ok": False, "reasons": ["Inconnu"], "tips": []})

    # ---- commitments (15)
    advances = db.scalars(select(Advance).where(Advance.user_id == user.id)).all()
    active_adv = [a for a in advances if a.status == "active"]
    if any(a.status in ("repaid", "late", "active") for a in advances):
        repaid = sum(1 for a in advances if a.status == "repaid")
        late = sum(1 for a in advances if a.status == "late")
        pct = _clamp(0.6 + 0.2 * repaid - 0.4 * late - (0.1 if active_adv else 0))
        ok = not active_adv and not late
        dims.append({"dim": "commitments", "title": "Engagements", "weight": 15, "pct": pct, "known": True,
                     "label": "Ma 3andekch dyoun tawa" if ok else "Avance en cours", "ok": ok,
                     "reasons": [f"{repaid} avances rajja3tha", f"{len(active_adv)} en cours"], "tips": []})
    else:
        dims.append({"dim": "commitments", "title": "Engagements", "weight": 15, "pct": 0, "known": False,
                     "label": "Ma 3andekch dyoun tawa", "ok": True,
                     "reasons": ["Inconnu: 7atta crédit — mouch négatif"], "tips": []})

    known_w = sum(d["weight"] for d in dims if d["known"])
    total = round(100 * sum(d["pct"] * d["weight"] for d in dims if d["known"]) / known_w) if known_w else 0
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
    return {"total": total, "confidence": round(known_w / 100, 2), "breakdown": dims, "tier": tier,
            "active_months": active_months}


def confidence_label(c: float) -> str:
    return "Forte" if c >= 0.85 else "Moyenne" if c >= 0.5 else "Faible"


def snapshot(db: Session, user: User) -> ScoreSnapshot:
    res = compute(db, user)
    snap = ScoreSnapshot(user_id=user.id, total=res["total"], confidence=res["confidence"],
                         breakdown=res["breakdown"])
    db.add(snap)
    return snap


def latest(db: Session, user_id: int) -> ScoreSnapshot | None:
    return db.scalar(select(ScoreSnapshot).where(ScoreSnapshot.user_id == user_id)
                     .order_by(ScoreSnapshot.created_at.desc(), ScoreSnapshot.id.desc()))
