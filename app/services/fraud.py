"""TrustAI: explainable rules + a statistical anomaly score vs the collector's own history.
(The Isolation Forest trained on synthetic data, step 10 of PLAN.md, plugs in at `model_score`.)

Risk = max(rule level, model level). low -> confirmed, medium -> provisional (points pending),
high -> flagged for human review. An anomaly is not a proof: the collector can contest.
"""
import math
import statistics
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import FraudAlert, Material, PointPrice, Sale, SaleItem, SaleParticipant, User

LEVELS = {"low": 0, "medium": 1, "high": 2}
MODEL_VERSION = "rules-1+zlog-1"


def _collector_history_kg(db: Session, collector_id: int, exclude_sale: int) -> list[float]:
    rows = db.execute(
        select(Sale.id, func.sum(SaleItem.weight_g))
        .join(SaleItem, SaleItem.sale_id == Sale.id)
        .join(SaleParticipant, SaleParticipant.sale_id == Sale.id)
        .where(SaleParticipant.collector_id == collector_id, Sale.status == "confirmed", Sale.id != exclude_sale)
        .group_by(Sale.id)
    ).all()
    return [w / 1000 for _, w in rows if w]


def features(db: Session, sale: Sale) -> dict:
    total_kg = sum(i.weight_g for i in sale.items) / 1000
    pids = [p.collector_id for p in sale.participants]
    hist = _collector_history_kg(db, pids[0], sale.id) if pids else []
    median = statistics.median(hist) if hist else None
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    sales_today = db.scalar(select(func.count(Sale.id)).join(SaleParticipant)
                            .where(SaleParticipant.collector_id.in_(pids), Sale.created_at >= today,
                                   Sale.id != sale.id)) or 0
    user = db.get(User, pids[0]) if pids else None
    age_days = (datetime.now() - user.created_at).days if user and user.created_at else 0
    price_dev = 0.0
    for it in sale.items:
        ref = db.scalar(select(PointPrice.price_millimes_per_kg)
                        .where(PointPrice.point_id == sale.point_id, PointPrice.material_id == it.material_id))
        if ref:
            price_dev = max(price_dev, abs(it.price_per_kg_millimes - ref) / ref)
    return {"total_kg": total_kg, "median_kg": median, "n_hist": len(hist), "sales_today": sales_today,
            "age_days": age_days, "price_dev": price_dev, "hour": datetime.now().hour}


def assess(db: Session, sale: Sale) -> tuple[float, str, list[str]]:
    f = features(db, sale)
    reasons: list[tuple[str, str]] = []
    mats = {m.id: m for m in db.scalars(select(Material))}
    for it in sale.items:
        kg = it.weight_g / 1000
        if kg > 300:
            reasons.append(("high", f"{kg:g} kg {mats[it.material_id].name_darija.lower()} — akther men 300 kg l barbech 3la sa9ih"))
    if f["median_kg"] and f["n_hist"] >= 5 and f["total_kg"] > 4 * f["median_kg"]:
        reasons.append(("medium", f"Wazn {f['total_kg']:g} kg > 4× el médiane mte3ou ({f['median_kg']:.0f} kg)"))
    if f["sales_today"] >= 5:
        reasons.append(("medium", f"{f['sales_today'] + 1} ventes elyoum (barcha)"))
    if f["price_dev"] > 0.30:
        reasons.append(("medium", f"Soum b3id 3la tarif el point ({f['price_dev']:.0%})"))
    if f["age_days"] < 7 and f["total_kg"] > 120:
        reasons.append(("medium", "Compte jdid w awel bi3a kbira barcha"))

    # ---- photos & declaration checks (sale declared by the collector, or photos taken at the point)
    from app.services.images import find_reuse
    for it in sale.items:
        other = find_reuse(db, it.photo_hash, sale.id)
        if other:
            reasons.append(("high", f"Taswira {mats[it.material_id].name_darija.lower()} deja mesta3mla (vente #{other})"))
        if it.declared_weight_g and it.weight_g:
            gap = abs(it.weight_g - it.declared_weight_g) / max(it.declared_weight_g, 1)
            if gap > 0.25:
                reasons.append(("medium", f"{mats[it.material_id].name_darija}: déclaré {it.declared_weight_g / 1000:g} kg,"
                                          f" mizan {it.weight_g / 1000:g} kg ({gap:.0%})"))
    # AI ①: does the photo show the declared material?
    from app.services.material_ai import LABELS
    for it in sale.items:
        code = mats[it.material_id].code
        if it.ai_material and it.ai_conf and it.ai_conf >= 0.6 and it.ai_material != code:
            if it.ai_material == "other":
                reasons.append(("medium", f"AI: taswira '{mats[it.material_id].name_darija}' ma fihech matière "
                                          f"recyclable ({it.ai_conf:.0%})"))
            else:
                reasons.append(("medium", f"AI: taswira fiha {LABELS[it.ai_material].lower()}, mouch "
                                          f"{mats[it.material_id].name_darija.lower()} ({it.ai_conf:.0%})"))
    if sale.channel == "phone" and not any(i.photo_hash for i in sale.items):
        reasons.append(("medium", "Déclaration bla 7atta taswira"))
    if sale.lat is not None and sale.lng is not None:
        from app.models import CollectionPoint
        pt = db.get(CollectionPoint, sale.point_id)
        if pt and pt.lat is not None:
            km = _km(sale.lat, sale.lng, pt.lat, pt.lng)
            if km > 15:
                reasons.append(("medium", f"Déclaré b3id {km:.0f} km 3al point"))

    # anomaly score: distance of log(weight) from the collector's median, 0..1
    model_score = 0.0
    if f["n_hist"] >= 5 and f["median_kg"]:
        z = abs(math.log1p(f["total_kg"]) - math.log1p(f["median_kg"])) / 0.6
        model_score = min(1.0, z / 4)
        if model_score > 0.75 and not any(r[0] == "high" for r in reasons):
            reasons.append(("medium", f"Modèle TrustAI: vente inhabituelle (score {model_score:.2f})"))

    level = max((r[0] for r in reasons), key=lambda lv: LEVELS[lv], default="low")
    score = max(model_score, {"low": 0.05, "medium": 0.55, "high": 0.92}[level])
    return round(score, 2), level, [r[1] for r in reasons]


def _km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = math.pi / 180
    a = (math.sin((lat2 - lat1) * r / 2) ** 2
         + math.cos(lat1 * r) * math.cos(lat2 * r) * math.sin((lng2 - lng1) * r / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def open_alert(db: Session, sale: Sale, reasons: list[str]) -> FraudAlert:
    alert = FraudAlert(sale_id=sale.id, risk_score=sale.risk_score or 0, risk_level=sale.risk_level or "high",
                       reasons=reasons, model_version=MODEL_VERSION, status="open")
    db.add(alert)
    return alert


def recent_alerts(db: Session, days: int = 30):
    return db.scalars(select(FraudAlert).where(FraudAlert.created_at >= datetime.now() - timedelta(days=days))
                      .order_by(FraudAlert.created_at.desc())).all()
