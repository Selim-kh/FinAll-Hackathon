"""Sale flow: draft -> identify participants -> lines -> submit (fraud check) -> PIN confirmations -> pay.

All side effects of a confirmed sale happen in ONE DB transaction: wallet credit, insurance contribution,
advance repayment, points (pending if medium risk), eco ledger, referral bonus, score snapshot, audit.
"""
import math
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (Advance, Card, CollectionPoint, EcoLedger, InsuranceContrib, Material, PointPrice,
                        PointsLedger, Referral, Sale, SaleItem, SaleParticipant, User)
from app.services import audit, fraud, scoring
from app.services.accounts import find_by_identifier
from app.services.insights import WAIT_HOURS, due_of
from app.services.wallet import WalletError, get_wallet, money, post

SALE_POINTS = 10                # reward points per confirmed sale (illustrative)
INSURANCE_MILLIMES_PER_KG = 5   # micro-insurance per kg (opt-in)
BONUS = {"individual": (50, 20), "duo_new": (70, 40), "duo_members": (10, 10)}  # (sponsor/member, newcomer)
POINT_ONBOARD = 30
LOYALTY_BONUS = 15  # point owner: a collector came back a 3rd time within 30 days (once a month per collector)
# The point's wallet cannot pay the whole sale: the COLLECTOR chooses (PIN) what happens.
#   partial   -> the point pays what it has now, the rest becomes a debt
#   wait      -> the whole sale becomes a debt
#   cash      -> the point pays cash now (less good for the point's score than wallet)
#   elsewhere -> ticket cancelled, the collector goes to another point (no penalty for him)
# A debt has a deadline (WAIT_HOURS) and the point pays a waiting bonus on top, per started day.
FALLBACKS = ("partial", "wait", "cash", "elsewhere")
WAIT_RATE_PER_DAY = 0.005   # 0.5 % of the amount still due, per started day
WAIT_RATE_CAP = 0.03        # at most 3 %
WAIT_POINTS_PER_DAY = 5     # loyalty points offered by Raskl for waiting (never in the financial score)
WAIT_POINTS_CAP = 15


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
        raise SaleError("A5tar wallet walla cash.")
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


def point_balance(db: Session, point: CollectionPoint) -> int:
    return get_wallet(db, db.get(User, point.owner_user_id)).balance_millimes


def _point_pays(db: Session, sale: Sale, point: CollectionPoint, now: datetime, amount: int,
                label: str | None = None) -> None:
    """Wallet payment = real transfer: the point's wallet pays the collectors (never money from nowhere)."""
    pw = get_wallet(db, db.get(User, point.owner_user_id))
    if pw.balance_millimes < amount:
        raise SaleError(f"Rasid wallet el point ma ykaffich ({money(pw.balance_millimes)} DT /"
                        f" {money(amount)} DT).")
    try:
        post(db, pw, "sale_payout", -amount, label or f"Khlast bi3a #{sale.id}", "sale", sale.id, when=now,
             cap=False)
    except WalletError as exc:
        raise SaleError(str(exc)) from None


def _credit_one(db: Session, sale: Sale, user: User, share_pct: int, chunk: int, label: str, now: datetime) -> None:
    """Credit a collector's part of `chunk` (all or part of the sale), with the per-kg insurance and the advance
    repayment taken in proportion of what is really paid."""
    w = get_wallet(db, user)
    amount = round(chunk * share_pct / 100)
    if not amount:
        return
    post(db, w, "sale_credit", amount, label, "sale", sale.id, when=now)
    if user.insurance_opt_in and sale.total_millimes:
        total_kg = sum(i.weight_g for i in sale.items) / 1000
        prem = round(INSURANCE_MILLIMES_PER_KG * total_kg * share_pct / 100 * chunk / sale.total_millimes)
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


# ------------------------------------------------------------------ the point cannot pay everything

def shortfall(db: Session, sale: Sale) -> int:
    """Millimes missing in the point's wallet to pay this sale now (0 = it can pay)."""
    if sale.payment_method != "wallet" or sale.status != "pending_confirmation":
        return 0
    return max(0, sale.total_millimes - point_balance(db, db.get(CollectionPoint, sale.point_id)))


def overdue_debts(db: Session, point: CollectionPoint, now: datetime | None = None) -> list[Sale]:
    now = now or datetime.now()
    rows = db.scalars(select(Sale).where(Sale.point_id == point.id, Sale.status == "confirmed",
                                         Sale.paid.is_(False))).all()
    return [s for s in rows if due_of(s) and due_of(s) < now]


def choose_fallback(db: Session, sale: Sale, choice: str) -> None:
    if choice not in FALLBACKS:
        raise SaleError("A5tar: nestanna, cash, walla point ekher.")
    point = db.get(CollectionPoint, sale.point_id)
    if choice in ("partial", "wait") and overdue_debts(db, point):
        raise SaleError("El point hedha 3andou dyoun fet délai-hom: ma ynajjemch ykhallsek ba3d. "
                        "A5tar cash walla point ekher.")
    if choice == "partial" and point_balance(db, point) <= 0:
        choice = "wait"
    sale.fallback = choice
    if choice == "cash":
        sale.payment_method = "cash"
    audit.log(db, "sale_fallback", target_type="sale", target_id=sale.id, choice=choice)


def cancel(db: Session, sale: Sale, actor_id: int | None, reason: str, lack_of_funds: bool = False) -> None:
    """Cancelled ticket: never counted against the collector (it is not a fraud rejection)."""
    if sale.status not in ("draft", "pending_confirmation"):
        raise SaleError("El ticket hedha ma3adech yetbattel.")
    sale.status = "cancelled"
    sale.point_note = reason[:300]
    audit.log(db, "sale_cancelled", actor_id=actor_id, target_type="sale", target_id=sale.id,
              lack_of_funds=lack_of_funds)
    if lack_of_funds:
        point = db.get(CollectionPoint, sale.point_id)
        scoring.record_point(db, point, f"Bi3a #{sale.id} t5asret: rasid wallet ma ykaffich "
                                        f"({sale.total_millimes / 1000:.2f} DT)")


def confirm(db: Session, sale: Sale, collector_id: int, method: str, choice: str | None = None) -> str:
    """PIN already checked. If the point cannot pay, the collector's choice comes with his PIN."""
    if sale.status != "pending_confirmation":
        raise SaleError("El vente hedhi mouch f attente de confirmation.")
    if not any(p.collector_id == collector_id for p in sale.participants):
        raise SaleError("Mouch participant f el ticket.")
    if shortfall(db, sale) > 0 and not sale.fallback:
        if not choice:
            raise SaleError("Rasid wallet el point ma ykaffich: a5tar 9bal (nestanna, cash walla point ekher).")
        choose_fallback(db, sale, choice)
    if sale.fallback == "elsewhere":
        cancel(db, sale, collector_id, "El barbech mcha l point ekher: rasid wallet el point ma ykaffich.",
               lack_of_funds=True)
        return "cancelled"
    confirm_participant(db, sale, collector_id, method)
    if all_confirmed(sale):
        finalize(db, sale)
    return sale.status


def wait_rate(sale: Sale, now: datetime) -> float:
    start = sale.confirmed_at or now
    days = max(1, math.ceil((now - start).total_seconds() / 86400))
    return min(WAIT_RATE_CAP, WAIT_RATE_PER_DAY * days)


def debt_now(sale: Sale, now: datetime | None = None) -> dict:
    """What the point owes right now: rest, waiting bonus, total, deadline."""
    now = now or datetime.now()
    rest = max(0, sale.total_millimes - (sale.paid_millimes or 0))
    rate = wait_rate(sale, now)
    fee = round(rest * rate)
    due = due_of(sale)
    return {"rest": rest, "rate": rate, "fee": fee, "total": rest + fee, "due": due,
            "overdue": bool(due and due < now)}


def _pay_debt(db: Session, sale: Sale, point: CollectionPoint, available: int, now: datetime) -> tuple[int, int]:
    """Pay as much of the debt as `available` allows from the point's wallet (rest + bonus, in proportion)."""
    rest = sale.total_millimes - (sale.paid_millimes or 0)
    rate = wait_rate(sale, now)
    principal = rest if available >= rest + round(rest * rate) else int(available / (1 + rate))
    if principal <= 0:
        return 0, 0
    fee = round(principal * rate)
    _point_pays(db, sale, point, now, principal + fee, f"Khlas dette bi3a #{sale.id} (+prime {fee / 1000:.3f})")
    for p in sale.participants:
        user = db.get(User, p.collector_id)
        _credit_one(db, sale, user, p.share_pct, principal, f"Khlas bi3a #{sale.id} – {point.name}", now)
        bonus = round(fee * p.share_pct / 100)
        if bonus:
            post(db, get_wallet(db, user), "wait_bonus", bonus, f"Prime d'attente bi3a #{sale.id}", "sale",
                 sale.id, when=now)
    sale.paid_millimes = (sale.paid_millimes or 0) + principal
    sale.wait_fee_millimes = (sale.wait_fee_millimes or 0) + fee
    if sale.paid_millimes >= sale.total_millimes:
        _finish_debt(db, sale, now)
    return principal, fee


def _finish_debt(db: Session, sale: Sale, now: datetime) -> None:
    sale.paid, sale.paid_at = True, now
    days = max(1, math.ceil((now - (sale.confirmed_at or now)).total_seconds() / 86400))
    pts = min(WAIT_POINTS_CAP, WAIT_POINTS_PER_DAY * days)
    for p in sale.participants:
        db.add(PointsLedger(user_id=p.collector_id, amount=pts, reason="wait", ref_id=sale.id))


def auto_settle(db: Session, point: CollectionPoint) -> list[tuple[Sale, int, int]]:
    """Money just came into the point's wallet: it pays its debts first, oldest first."""
    now = datetime.now()
    out = []
    debts = db.scalars(select(Sale).where(Sale.point_id == point.id, Sale.status == "confirmed",
                                          Sale.paid.is_(False)).order_by(Sale.confirmed_at)).all()
    for sale in debts:
        bal = point_balance(db, point)
        if bal <= 0:
            break
        principal, fee = _pay_debt(db, sale, point, bal, now)
        if principal:
            out.append((sale, principal, fee))
            audit.log(db, "debt_auto_paid", target_type="sale", target_id=sale.id, principal=principal, fee=fee)
    for sale, principal, fee in out:
        scoring.record_point(db, point, f"Dette #{sale.id} tkhalset automatiquement "
                                        f"({principal / 1000:.2f} DT + prime {fee / 1000:.2f} DT)")
        for p in sale.participants:
            scoring.record(db, db.get(User, p.collector_id), f"Bi3a #{sale.id}: el point khallsek (+prime)")
    return out


def note_overdue(db: Session, point: CollectionPoint) -> list[Sale]:
    """Debts past their deadline: written once in the point's score history, with the reason."""
    late = [s for s in overdue_debts(db, point) if not s.overdue_noted]
    for s in late:
        s.overdue_noted = True
        audit.log(db, "debt_overdue", target_type="sale", target_id=s.id)
        rest = s.total_millimes - (s.paid_millimes or 0)
        scoring.record_point(db, point, f"Pénalité: dette #{s.id} fet el délai ({rest / 1000:.2f} DT)")
    return late


def unlock_welcome(db: Session, user_id: int) -> None:
    for p in db.scalars(select(PointsLedger).where(PointsLedger.user_id == user_id, PointsLedger.reason == "welcome",
                                                   PointsLedger.status == "locked")):
        p.status = "granted"


def _apply_confirmed(db: Session, sale: Sale) -> None:
    now = datetime.now()
    point = db.get(CollectionPoint, sale.point_id)
    pay_now = sale.total_millimes if sale.payment_method in ("wallet", "cash") else 0
    if sale.payment_method == "wallet":
        bal = point_balance(db, point)
        if bal < sale.total_millimes:
            if sale.fallback == "partial":
                pay_now = bal
            elif sale.fallback == "wait":
                pay_now = 0
            else:
                raise SaleError(f"Rasid wallet el point ma ykaffich ({money(bal)} DT / "
                                f"{money(sale.total_millimes)} DT). El barbech lezem ya5tar: nestanna, cash walla "
                                f"point ekher.")
        if pay_now:
            _point_pays(db, sale, point, now, pay_now)
    sale.status = "confirmed"
    sale.confirmed_at = now
    sale.paid_millimes = pay_now
    sale.paid = pay_now >= sale.total_millimes
    sale.paid_at = now if sale.paid else None
    if not sale.paid:
        sale.due_at = now + timedelta(hours=WAIT_HOURS)
    unlock_welcome(db, point.owner_user_id)
    mats = {m.id: m for m in materials(db)}
    points_status = "pending" if sale.risk_level == "medium" else "granted"
    newcomers = {p.collector_id: _first_confirmed_sale(db, p.collector_id, sale.id) for p in sale.participants}

    for p in sale.participants:
        user = db.get(User, p.collector_id)
        share = p.share_pct / 100
        main = max(sale.items, key=lambda i: i.amount_millimes)
        label = f"Bi3 {mats[main.material_id].name_darija.lower()} – {point.name}"
        if len(sale.participants) == 2:
            label += " (duo)"
        unlock_welcome(db, user.id)
        if sale.payment_method == "wallet" and pay_now:
            _credit_one(db, sale, user, p.share_pct, pay_now, label, now)
        db.add(PointsLedger(user_id=user.id, amount=SALE_POINTS, reason="sale", status=points_status,
                            ref_id=sale.id))
        if sale.risk_level == "low":
            for it in sale.items:
                kg = it.weight_g / 1000 * share
                db.add(EcoLedger(user_id=user.id, governorate=point.governorate, material_id=it.material_id,
                                 kg=kg, eco_points=round(kg * mats[it.material_id].eco_points_per_kg),
                                 month=now.strftime("%Y-%m"), sale_id=sale.id))

    _referral_bonus(db, sale, newcomers, points_status)
    _loyalty_bonus(db, sale)
    debt = sale.total_millimes - pay_now
    for p in sale.participants:
        reason = f"Bi3a #{sale.id} m2akda ({sale.total_millimes / 1000:.2f} DT)"
        if debt:
            reason = f"Bi3a #{sale.id} m2akda, el point ykhallsek {debt / 1000:.2f} DT 9bal {sale.due_at:%d/%m %Hh}"
        scoring.record(db, db.get(User, p.collector_id), reason)
    if debt:
        why = (f"Bi3a #{sale.id}: dette {debt / 1000:.2f} DT (barbech stanna), délai {sale.due_at:%d/%m %Hh}"
               if pay_now == 0 else f"Bi3a #{sale.id}: {pay_now / 1000:.2f} DT tawa, dette {debt / 1000:.2f} DT")
    elif sale.payment_method == "cash":
        why = f"Bi3a #{sale.id} tkhalset cash (wallet ywazen akther)"
    else:
        why = f"Bi3a #{sale.id} tkhalset wallet fel blasa"
    scoring.record_point(db, point, why)
    audit.log(db, "sale_paid", target_type="sale", target_id=sale.id, method=sale.payment_method,
              total=sale.total_millimes)


def _loyalty_bonus(db: Session, sale: Sale) -> None:
    """« Parrainage de fidélité »: a point that makes collectors come back earns points, like a referral.
    3rd confirmed sale of the same collector at the same point within 30 days -> +15 for the point,
    at most once per collector and per 30 days. Never on a sale under review."""
    if sale.risk_level == "high":
        return
    now = datetime.now()
    owner = db.get(CollectionPoint, sale.point_id).owner_user_id
    db.flush()
    for p in sale.participants:
        n = db.scalar(select(func.count(Sale.id)).join(SaleParticipant).where(
            SaleParticipant.collector_id == p.collector_id, Sale.point_id == sale.point_id,
            Sale.status == "confirmed", Sale.confirmed_at >= now - timedelta(days=30))) or 0
        if n < 3:
            continue
        recent = db.scalar(select(func.count(PointsLedger.id)).where(
            PointsLedger.user_id == owner, PointsLedger.reason == "loyalty", PointsLedger.ref_id == p.collector_id,
            PointsLedger.created_at >= now - timedelta(days=30)))
        if not recent:
            db.add(PointsLedger(user_id=owner, amount=LOYALTY_BONUS, reason="loyalty", ref_id=p.collector_id))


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


# ------------------------------------------------------------------ pay later

def settle(db: Session, sale: Sale, method: str) -> tuple[int, int]:
    """The point pays a debt: what is left + the waiting bonus. Returns (rest paid, bonus)."""
    if sale.status != "confirmed" or sale.paid:
        raise SaleError("El bi3a hedhi deja mkhalsa walla mouch m2akda.")
    if method not in ("wallet", "cash"):
        raise SaleError("A5tar wallet walla cash.")
    now = datetime.now()
    point = db.get(CollectionPoint, sale.point_id)
    d = debt_now(sale, now)
    if method == "wallet":
        if point_balance(db, point) < d["total"]:
            raise SaleError(f"Rasid wallet el point ({money(point_balance(db, point))} DT) ma ykaffich: lezem "
                            f"{money(d['total'])} DT (dont prime {money(d['fee'])} DT). Recharge walla cash.")
        principal, fee = _pay_debt(db, sale, point, d["total"], now)
    else:  # cash handed over at the point (rest + bonus), the collector sees it in his history
        principal, fee = d["rest"], d["fee"]
        sale.paid_millimes = sale.total_millimes
        sale.wait_fee_millimes = (sale.wait_fee_millimes or 0) + fee
        _finish_debt(db, sale, now)
    audit.log(db, "sale_settled", target_type="sale", target_id=sale.id, method=method, total=principal, fee=fee)
    scoring.record_point(db, point, f"Dette #{sale.id} tkhalset {method} ({principal / 1000:.2f} DT + prime "
                                    f"{fee / 1000:.2f} DT){' — ba3d el délai' if d['overdue'] else ''}")
    return principal, fee


def unpaid_debt(db: Session, point_id: int) -> tuple[int, int]:
    """(number, millimes) of confirmed sales the point still owes."""
    rows = db.scalars(select(Sale).where(Sale.point_id == point_id, Sale.status == "confirmed",
                                         Sale.paid.is_(False))).all()
    return len(rows), sum(r.total_millimes - (r.paid_millimes or 0) for r in rows)


# ------------------------------------------------------------------ sale declared by the collector

def declare(db: Session, collector: User, point: CollectionPoint, lines: list[dict], note: str = "",
            lat: float | None = None, lng: float | None = None,
            client_uuid: str | None = None) -> Sale:
    """lines: [{material_id, kg, photo: (url, phash) | None}]. Nothing is paid here: the point decides."""
    if not point.verified:
        raise SaleError("El point hedha mazel mouch vérifié.")
    if collector.status != "active":
        raise SaleError("Compte msakker.")
    lines = [ln for ln in lines if ln.get("kg") and ln["kg"] > 0]
    if not lines:
        raise SaleError("Zid 3al a9al matière we7da b wazn-ha.")
    open_n = db.scalar(select(func.count(Sale.id)).join(SaleParticipant)
                       .where(SaleParticipant.collector_id == collector.id, Sale.status == "declared")) or 0
    if open_n >= 3:
        raise SaleError("3andek deja 3 déclarations testanna. Stanna el point yjawbek.")
    sale = Sale(client_uuid=client_uuid or str(uuid.uuid4()), point_id=point.id, created_by_user_id=collector.id,
                channel="phone", status="draft", note=(note or "").strip()[:300] or None, lat=lat, lng=lng)
    db.add(sale)
    db.flush()
    sale.participants.append(SaleParticipant(collector_id=collector.id, share_pct=100))
    pr = prices(db, point.id)
    for ln in lines:
        if ln["kg"] > 5000 or ln["material_id"] not in pr:
            raise SaleError("Wazn walla matière mouch s7i7a.")
        g = round(ln["kg"] * 1000)
        photo = ln.get("photo") or (None, None)
        sale.items.append(SaleItem(material_id=ln["material_id"], weight_g=g, declared_weight_g=g,
                                   price_per_kg_millimes=pr[ln["material_id"]],
                                   amount_millimes=round(ln["kg"] * pr[ln["material_id"]]),
                                   photo_path=photo[0], photo_hash=photo[1]))
    sale.total_millimes = sum(i.amount_millimes for i in sale.items)
    from app.services import images
    for it in sale.items:
        images.tag_item(it)
    db.flush()
    sale.risk_score, sale.risk_level, sale.risk_reasons = fraud.assess(db, sale)
    sale.status = "declared"
    audit.log(db, "sale_declared", actor_id=collector.id, target_type="sale", target_id=sale.id,
              point=point.id, risk=sale.risk_level)
    return sale


def accept_declared(db: Session, sale: Sale, agent: User, weights_kg: dict[int, float], method: str) -> None:
    """The agent weighs for real (his weight wins) and chooses how to pay. Then the collector confirms by PIN."""
    if sale.status != "declared":
        raise SaleError("El déclaration hedhi deja t3aljet.")
    if method not in ("wallet", "cash"):
        raise SaleError("A5tar wallet walla cash.")
    for it in sale.items:
        kg = weights_kg.get(it.id)
        if kg is None or kg < 0 or kg > 5000:
            raise SaleError("Ekteb el wazn el 7a9i9i l kol matière.")
        it.weight_g = round(kg * 1000)
        it.amount_millimes = round(kg * it.price_per_kg_millimes)
    sale.items[:] = [i for i in sale.items if i.weight_g > 0]
    if not sale.items:
        raise SaleError("Wazn 0: refusi el déclaration bel a7sen.")
    sale.total_millimes = sum(i.amount_millimes for i in sale.items)
    # not enough in the point's wallet: no error here, the collector chooses at the PIN (wait, cash, elsewhere)
    sale.payment_method = method
    db.flush()
    sale.risk_score, sale.risk_level, sale.risk_reasons = fraud.assess(db, sale)
    sale.status = "pending_confirmation"
    audit.log(db, "declaration_accepted", actor_id=agent.id, target_type="sale", target_id=sale.id, method=method)


def refuse_declared(db: Session, sale: Sale, agent: User, reason: str) -> None:
    if sale.status != "declared":
        raise SaleError("El déclaration hedhi deja t3aljet.")
    if len((reason or "").strip()) < 3:
        raise SaleError("Ekteb sbab el refus.")
    sale.status = "refused"
    sale.point_note = reason.strip()[:300]
    audit.log(db, "declaration_refused", actor_id=agent.id, target_type="sale", target_id=sale.id)
    scoring.record_point(db, db.get(CollectionPoint, sale.point_id), f"Déclaration #{sale.id} refusée")
