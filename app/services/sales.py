"""Sale flow: draft -> identify participants -> lines -> submit (fraud check) -> PIN confirmations -> pay.

All side effects of a confirmed sale happen in ONE DB transaction: wallet credit, insurance contribution,
advance repayment, points (pending if medium risk), eco ledger, referral bonus, score snapshot, audit.
"""
import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (Advance, Card, CollectionPoint, EcoLedger, InsuranceContrib, Material, PointPrice,
                        PointsLedger, Referral, Sale, SaleItem, SaleParticipant, User)
from app.services import audit, fraud, scoring
from app.services.accounts import find_by_identifier
from app.services.wallet import get_wallet, post

SALE_POINTS = 10                # reward points per confirmed sale (illustrative)
INSURANCE_MILLIMES_PER_KG = 5   # micro-insurance per kg (opt-in)
BONUS = {"individual": (50, 20), "duo_new": (70, 40), "duo_members": (10, 10)}  # (sponsor/member, newcomer)
POINT_ONBOARD = 30


class SaleError(Exception):
    pass


def materials(db: Session) -> list[Material]:
    return db.scalars(select(Material).order_by(Material.id)).all()


def prices(db: Session, point_id: int) -> dict[int, int]:
    return {p.material_id: p.price_millimes_per_kg
            for p in db.scalars(select(PointPrice).where(PointPrice.point_id == point_id))}


def create_draft(db: Session, point: CollectionPoint, user: User, client_uuid: str | None = None) -> Sale:
    client_uuid = client_uuid or str(uuid.uuid4())
    existing = db.scalar(select(Sale).where(Sale.client_uuid == client_uuid))
    if existing:  # idempotent: the same uuid twice never counts twice
        return existing
    sale = Sale(client_uuid=client_uuid, point_id=point.id, created_by_user_id=user.id, status="draft")
    db.add(sale)
    db.flush()
    return sale


def _editable(sale: Sale) -> None:
    if sale.status != "draft":
        raise SaleError("El vente hedhi ma3adech tetbaddel.")


def add_participant(db: Session, sale: Sale, identifier: str) -> User:
    _editable(sale)
    collector = find_by_identifier(db, identifier)
    if not collector or collector.role != "collector":
        raise SaleError("Ma l9inech barbech b el code / noumrou hedha.")
    if collector.status != "active":
        raise SaleError("El compte hedha msakker.")
    if any(p.collector_id == collector.id for p in sale.participants):
        raise SaleError("Deja mawjoud fel ticket.")
    if len(sale.participants) >= 2:
        raise SaleError("Ticket we7ed = 2 barbecha max (jam3a m3a sa7bek).")
    sale.participants.append(SaleParticipant(collector_id=collector.id, share_pct=100))
    _reshare(sale)
    return collector


def remove_participant(db: Session, sale: Sale, collector_id: int) -> None:
    _editable(sale)
    sale.participants[:] = [p for p in sale.participants if p.collector_id != collector_id]
    _reshare(sale)


def _reshare(sale: Sale) -> None:
    n = len(sale.participants)
    for p in sale.participants:
        p.share_pct = 100 // n if n else 100


def add_item(db: Session, sale: Sale, material_id: int, kg: float, photo_path: str | None = None) -> SaleItem:
    _editable(sale)
    if kg <= 0 or kg > 5000:
        raise SaleError("El wazn mouch s7i7.")
    price = prices(db, sale.point_id).get(material_id)
    if price is None:
        raise SaleError("Ma famma 7atta tarif l el matière hedhi.")
    item = SaleItem(material_id=material_id, weight_g=round(kg * 1000), price_per_kg_millimes=price,
                    amount_millimes=round(kg * price), photo_path=photo_path)
    sale.items.append(item)
    sale.total_millimes = sum(i.amount_millimes for i in sale.items)
    return item


def remove_item(db: Session, sale: Sale, item_id: int) -> None:
    _editable(sale)
    sale.items[:] = [i for i in sale.items if i.id != item_id]
    sale.total_millimes = sum(i.amount_millimes for i in sale.items)


def submit(db: Session, sale: Sale, payment_method: str = "wallet") -> None:
    _editable(sale)
    if payment_method not in ("cash", "wallet"):
        raise SaleError("A5tar cash walla wallet.")
    sale.payment_method = payment_method
    if not sale.participants:
        raise SaleError("Zid el barbech (code carte walla telifoun).")
    if not sale.items:
        raise SaleError("Zid 3al a9al matière we7da.")
    score, level, reasons = fraud.assess(db, sale)
    sale.risk_score, sale.risk_level = score, level
    sale.status = "pending_confirmation"
    sale.risk_reasons = reasons
    audit.log(db, "sale_submitted", actor_id=sale.created_by_user_id, target_type="sale", target_id=sale.id,
              risk=level, kg=sum(i.weight_g for i in sale.items) / 1000)


def confirm_participant(db: Session, sale: Sale, collector_id: int, method: str) -> None:
    if sale.status != "pending_confirmation":
        raise SaleError("El vente hedhi mouch f attente de confirmation.")
    part = next((p for p in sale.participants if p.collector_id == collector_id), None)
    if not part:
        raise SaleError("Mouch participant f el ticket.")
    part.confirmed, part.confirmed_at, part.confirm_method = True, datetime.now(), method
    audit.log(db, "sale_confirmed_by", actor_id=collector_id, target_type="sale", target_id=sale.id, method=method)


def all_confirmed(sale: Sale) -> bool:
    return bool(sale.participants) and all(p.confirmed for p in sale.participants)


def _first_confirmed_sale(db: Session, collector_id: int, sale_id: int) -> bool:
    n = db.scalar(select(func.count(Sale.id)).join(SaleParticipant)
                  .where(SaleParticipant.collector_id == collector_id, Sale.status == "confirmed",
                         Sale.id != sale_id))
    return n == 0


def finalize(db: Session, sale: Sale) -> None:
    """Called when every participant has confirmed. Pays, or holds the sale for human review."""
    if sale.status != "pending_confirmation" or not all_confirmed(sale):
        raise SaleError("Lezem kol el participants yakkdou bel PIN.")
    if sale.risk_level == "high":
        sale.status = "flagged"
        fraud.open_alert(db, sale, sale.risk_reasons or ["Risque élevé"])
        audit.log(db, "sale_flagged", target_type="sale", target_id=sale.id)
        return
    _apply_confirmed(db, sale)


def _apply_confirmed(db: Session, sale: Sale) -> None:
    now = datetime.now()
    sale.status = "confirmed"
    sale.confirmed_at = now
    sale.paid = True
    point = db.get(CollectionPoint, sale.point_id)
    mats = {m.id: m for m in materials(db)}
    points_status = "pending" if sale.risk_level == "medium" else "granted"
    newcomers = {p.collector_id: _first_confirmed_sale(db, p.collector_id, sale.id) for p in sale.participants}
    total_kg = sum(i.weight_g for i in sale.items) / 1000

    for p in sale.participants:
        user = db.get(User, p.collector_id)
        share = p.share_pct / 100
        amount = round(sale.total_millimes * share)
        main = max(sale.items, key=lambda i: i.amount_millimes)
        label = f"Bi3 {mats[main.material_id].name_darija.lower()} – {point.name}"
        if len(sale.participants) == 2:
            label += " (duo)"
        if sale.payment_method == "wallet":
            w = get_wallet(db, user)
            post(db, w, "sale_credit", amount, label, "sale", sale.id, when=now)
            if user.insurance_opt_in:
                prem = round(INSURANCE_MILLIMES_PER_KG * total_kg * share)
                if prem:
                    post(db, w, "insurance", -prem, "Assurance bel kilo", "sale", sale.id, when=now)
                    db.add(InsuranceContrib(user_id=user.id, sale_id=sale.id, millimes=prem))
            adv = db.scalar(select(Advance).where(Advance.user_id == user.id, Advance.status == "active"))
            if adv:
                repay = min(adv.remaining_millimes, amount * adv.retain_pct // 100)
                if repay:
                    post(db, w, "advance_repay", -repay, "Tasbi9a: 20 % men el bi3a", "advance", adv.id, when=now)
                    adv.remaining_millimes -= repay
                    if adv.remaining_millimes <= 0:
                        adv.status = "repaid"
        db.add(PointsLedger(user_id=user.id, amount=SALE_POINTS, reason="sale", status=points_status,
                            ref_id=sale.id))
        if sale.risk_level == "low":
            for it in sale.items:
                kg = it.weight_g / 1000 * share
                db.add(EcoLedger(user_id=user.id, governorate=point.governorate, material_id=it.material_id,
                                 kg=kg, eco_points=round(kg * mats[it.material_id].eco_points_per_kg),
                                 month=now.strftime("%Y-%m"), sale_id=sale.id))

    _referral_bonus(db, sale, newcomers, points_status)
    for p in sale.participants:
        scoring.snapshot(db, db.get(User, p.collector_id))
    audit.log(db, "sale_paid", target_type="sale", target_id=sale.id, method=sale.payment_method,
              total=sale.total_millimes)


def _referral_bonus(db: Session, sale: Sale, newcomers: dict[int, bool], status: str) -> None:
    """Only ONE bonus per sale (the highest), never on a sale under review, newcomer bonus once per person."""
    if sale.risk_level == "high":
        return
    ids = [p.collector_id for p in sale.participants]
    candidates = []  # (value, [(user_id, pts, reason)])
    if len(ids) == 2:
        a, b = ids
        if newcomers[a] != newcomers[b]:
            new, member = (a, b) if newcomers[a] else (b, a)
            candidates.append((BONUS["duo_new"][0], [(member, BONUS["duo_new"][0], "duo"),
                                                     (new, BONUS["duo_new"][1], "duo")]))
        elif not newcomers[a]:
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            done = db.scalar(select(func.count(PointsLedger.id)).where(
                PointsLedger.user_id.in_(ids), PointsLedger.reason == "duo", PointsLedger.created_at >= today))
            if not done:
                candidates.append((BONUS["duo_members"][0] * 2, [(a, 10, "duo"), (b, 10, "duo")]))
    for cid in ids:
        if newcomers[cid]:
            ref = db.scalar(select(Referral).where(Referral.newcomer_id == cid, Referral.status == "pending"))
            if ref:
                candidates.append((BONUS["individual"][0], [(ref.sponsor_id, BONUS["individual"][0], "referral"),
                                                            (cid, BONUS["individual"][1], "referral")]))
    if candidates:
        _, grants = max(candidates, key=lambda c: c[0])
        for uid, pts, reason in grants:
            db.add(PointsLedger(user_id=uid, amount=pts, reason=reason, status=status, ref_id=sale.id))
    for cid in ids:  # pending referrals become granted after the first confirmed sale either way
        if newcomers[cid]:
            for ref in db.scalars(select(Referral).where(Referral.newcomer_id == cid, Referral.status == "pending")):
                ref.status, ref.granted_at = "granted", datetime.now()
            card = db.scalar(select(Card).where(Card.user_id == cid).order_by(Card.id))
            if card and card.issued_by_point_id == sale.point_id:
                owner = db.get(CollectionPoint, sale.point_id).owner_user_id
                db.add(PointsLedger(user_id=owner, amount=POINT_ONBOARD, reason="point_onboard", ref_id=sale.id))


def review(db: Session, sale: Sale, admin: User, decision: str, note: str = "") -> None:
    """Admin decision on a flagged sale: validate (pay) or reject."""
    from app.models import FraudAlert
    alert = db.scalar(select(FraudAlert).where(FraudAlert.sale_id == sale.id).order_by(FraudAlert.id.desc()))
    if sale.status != "flagged":
        raise SaleError("El vente hedhi mouch f vérification.")
    if decision == "validate":
        sale.risk_level = "low"
        _apply_confirmed(db, sale)
    elif decision == "reject":
        sale.status = "rejected"
    else:
        raise SaleError("Décision inconnue.")
    if alert:
        alert.status = "validated" if decision == "validate" else "rejected"
        alert.reviewed_by, alert.reviewed_at, alert.note = admin.id, datetime.now(), note or None
    audit.log(db, f"fraud_{decision}", actor_id=admin.id, target_type="sale", target_id=sale.id, note=note)
