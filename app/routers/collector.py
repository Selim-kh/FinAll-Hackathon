from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role, verify_csrf
from app.models import (Consent, FraudAlert, InsuranceContrib, Material, Partner, PointsLedger, Referral, Sale,
                        SaleParticipant, SavingsGoal, User, WalletTransaction)
from app.services import audit, insights, scoring, voice
from app.services import sales as sales_svc
from app.services import wallet as wallet_svc
from app.services.accounts import AuthError, check_pin
from app.services.cards import card_payload, qr_data_uri, qr_png
from app.services.dashboard import collector_dashboard
from app.i18n import t as tr
from app.templating import flash, render

router = APIRouter(prefix="/c")
guard = require_role("collector")

REWARDS = [  # points catalogue (illustrative, sponsors)
    ("gloves", "Gants de protection", 150, "shield"),
    ("bags", "5 sacs solides", 250, "recycle"),
    ("discount", "Remise 10 % 3and partenaire", 300, "coins"),
    ("transport", "Ticket transport (jem3a)", 400, "map-pin"),
    ("cart", "Charrette jdida", 2000, "store"),
]
LEVELS = [("green", "Green", 0), ("silver", "Silver", 500), ("gold", "Gold", 2000)]


def _back(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def _pin(request: Request, db: Session, user: User, pin: str, back: str) -> RedirectResponse | None:
    try:
        check_pin(db, user, pin)
    except AuthError as exc:
        flash(request, tr(exc.key, request.session.get("lang", "darija"), **exc.kw), "err")
        return _back(back)
    return None


def page(request, db, user, name, active, **ctx):
    return render(request, name, user=user, d=collector_dashboard(db, user), active=active, **ctx)


# ------------------------------------------------------------------ dashboard

@router.get("")
def dashboard(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    return page(request, db, user, "collector/dashboard.html", "home")


# ------------------------------------------------------------------ wallet (Flousi)

@router.get("/wallet")
def wallet(request: Request, tab: str = "withdraw", amount: str = "", provider: str = "",
           user: User = Depends(guard), db: Session = Depends(get_db)):
    w = wallet_svc.get_wallet(db, user)
    txs = db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == w.id)
                     .order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc()).limit(40)).all()
    month = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_in = sum(t.amount_millimes for t in txs if t.amount_millimes > 0 and t.created_at >= month)
    month_out = -sum(t.amount_millimes for t in txs if t.amount_millimes < 0 and t.created_at >= month)
    return page(request, db, user, "collector/wallet.html", "wallet", w=w, txs=txs, tab=tab, amount=amount,
                provider=provider, month_in=month_in, month_out=month_out, providers=wallet_svc.BILL_PROVIDERS,
                operators=wallet_svc.OPERATORS, cap=wallet_svc.LEVEL1_CAP)


@router.post("/wallet/{action}", dependencies=[Depends(verify_csrf)])
async def wallet_action(action: str, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    back = f"/c/wallet?tab={action}"
    if (r := _pin(request, db, user, form.get("pin", ""), back)):
        return r
    try:
        amount = wallet_svc.parse_amount(form.get("amount", ""))
        if action == "withdraw":
            wallet_svc.withdraw(db, user, amount)
            msg = f"Sa7bt {amount / 1000:.2f} DT. Okhth-hom 3and el point walla l'agent."
        elif action == "send":
            target = wallet_svc.transfer(db, user, form.get("to", ""), amount)
            msg = f"Ba3tht {amount / 1000:.2f} DT l {target.full_name}."
        elif action == "bill":
            wallet_svc.pay_bill(db, user, form.get("provider", ""), form.get("ref", ""), amount)
            msg = f"Factourat {form.get('provider')} tkhalset ({amount / 1000:.2f} DT)."
        elif action == "topup":
            wallet_svc.topup(db, user, form.get("operator", ""), form.get("phone", ""), amount)
            msg = f"Recharge {form.get('operator')} {amount / 1000:.2f} DT temmet."
        else:
            return _back("/c/wallet")
        db.commit()
        flash(request, msg)
    except wallet_svc.WalletError as exc:
        db.rollback()
        flash(request, str(exc), "err")
    return _back(back)


# ------------------------------------------------------------------ sales (3amaliyeti)

def _pending_sales(db: Session, user: User):
    return db.scalars(select(Sale).join(SaleParticipant)
                      .where(SaleParticipant.collector_id == user.id, SaleParticipant.confirmed.is_(False),
                             Sale.status == "pending_confirmation").order_by(Sale.created_at.desc())).all()


@router.get("/sales")
def sales(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    history = db.scalars(select(Sale).join(SaleParticipant).where(SaleParticipant.collector_id == user.id,
                                                                  Sale.status != "draft")
                         .order_by(Sale.created_at.desc()).limit(50)).all()
    mats = {m.id: m for m in db.scalars(select(Material))}
    alerts = {a.sale_id: a for a in db.scalars(select(FraudAlert).where(FraudAlert.sale_id.in_([s.id for s in history])))}
    return page(request, db, user, "collector/sales.html", "sales", history=history, pending=_pending_sales(db, user),
                mats=mats, alerts=alerts)


@router.get("/sales/pending")
def sales_pending(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    """Polled every 3 s by the phone: a sale entered at the point appears here to confirm."""
    mats = {m.id: m for m in db.scalars(select(Material))}
    return render(request, "collector/_pending.html", pending=_pending_sales(db, user), mats=mats, user=user)


@router.post("/sales/{sale_id}/confirm", dependencies=[Depends(verify_csrf)])
async def sale_confirm(sale_id: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    back = form.get("back") or "/c/sales"
    back = back if back.startswith("/c") else "/c/sales"
    if (r := _pin(request, db, user, form.get("pin", ""), back)):
        return r
    sale = db.get(Sale, sale_id)
    try:
        sales_svc.confirm_participant(db, sale, user.id, "phone")
        if sales_svc.all_confirmed(sale):
            sales_svc.finalize(db, sale)
        db.commit()
        flash(request, "Akkedt el bi3a! Flousek w no9atek tbaddlou." if sale.status == "confirmed" else
              ("El bi3a f vérification (TrustAI)." if sale.status == "flagged" else "Akkedt. Nestannew sa7bek."))
    except sales_svc.SaleError as exc:
        db.rollback()
        flash(request, str(exc), "err")
    return _back(back)


@router.post("/sales/{sale_id}/contest", dependencies=[Depends(verify_csrf)])
async def sale_contest(sale_id: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    alert = db.scalar(select(FraudAlert).join(Sale).join(SaleParticipant)
                      .where(FraudAlert.sale_id == sale_id, SaleParticipant.collector_id == user.id))
    if alert and alert.status == "open":
        alert.status = "contested"
        alert.note = (form.get("note") or "")[:300] or None
        audit.log(db, "fraud_contested", actor_id=user.id, target_type="sale", target_id=sale_id)
        db.commit()
        flash(request, "Contestation tba3thet. Insen men Raskl ychouf el dossier.")
    return _back("/c/sales")


# ------------------------------------------------------------------ score

@router.get("/score")
def score(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    res = scoring.compute(db, user)
    return page(request, db, user, "collector/score.html", "score", res=res, tiers=scoring.TIERS,
                conf_label=scoring.confidence_label(res["confidence"]))


# ------------------------------------------------------------------ goals + coach

@router.get("/goals")
def goals(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    goals = db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user.id)
                       .order_by(SavingsGoal.status, SavingsGoal.created_at.desc())).all()
    active = next((g for g in goals if g.status == "active"), None)
    return page(request, db, user, "collector/goals.html", "goals", goals=goals,
                coach=insights.coach(db, user, active), active_goal=active)


@router.post("/goals", dependencies=[Depends(verify_csrf)])
async def goal_create(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    try:
        target = wallet_svc.parse_amount(form.get("target", ""))
        monthly = wallet_svc.parse_amount(form.get("monthly")) if form.get("monthly") else None
    except wallet_svc.WalletError as exc:
        flash(request, str(exc), "err")
        return _back("/c/goals")
    title = (form.get("title") or "").strip()[:120] or "Hadaf jdid"
    db.add(SavingsGoal(user_id=user.id, title=title, target_millimes=target, monthly_plan_millimes=monthly))
    audit.log(db, "goal_created", actor_id=user.id, title=title)
    db.commit()
    flash(request, f"Hadaf jdid: {title}. Bon courage!")
    return _back("/c/goals")


@router.post("/goals/{goal_id}/{action}", dependencies=[Depends(verify_csrf)])
async def goal_action(goal_id: int, action: str, request: Request, user: User = Depends(guard),
                      db: Session = Depends(get_db)):
    form = await request.form()
    if (r := _pin(request, db, user, form.get("pin", ""), "/c/goals")):
        return r
    goal = db.get(SavingsGoal, goal_id)
    try:
        if not goal or goal.user_id != user.id:
            raise wallet_svc.WalletError("Hadaf mouch mawjoud.")
        if action == "save":
            wallet_svc.save_to_goal(db, user, goal, wallet_svc.parse_amount(form.get("amount", "")))
            msg = "Bravo! Zidt l hadfek." + (" 🎉 Wsolt l hadfek!" if goal.status == "done" else "")
        elif action == "break":
            wallet_svc.break_goal(db, user, goal)
            msg = "El flous rja3t lel wallet."
        else:
            return _back("/c/goals")
        db.commit()
        flash(request, msg)
    except wallet_svc.WalletError as exc:
        db.rollback()
        flash(request, str(exc), "err")
    return _back("/c/goals")


# ------------------------------------------------------------------ points + rewards

@router.get("/points")
def points(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    rows = db.scalars(select(PointsLedger).where(PointsLedger.user_id == user.id)
                      .order_by(PointsLedger.created_at.desc()).limit(40)).all()
    balance = db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                        .where(PointsLedger.user_id == user.id, PointsLedger.status == "granted"))
    earned = db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                       .where(PointsLedger.user_id == user.id, PointsLedger.status == "granted",
                              PointsLedger.amount > 0))
    pending = db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                        .where(PointsLedger.user_id == user.id, PointsLedger.status == "pending"))
    cur = [lv for lv in LEVELS if earned >= lv[2]][-1]
    nxt = next((lv for lv in LEVELS if lv[2] > earned), None)
    return page(request, db, user, "collector/points.html", "points", rows=rows, balance=balance, earned=earned,
                pending=pending, level=cur, next_level=nxt, rewards=REWARDS, levels=LEVELS)


@router.post("/points/redeem", dependencies=[Depends(verify_csrf)])
async def redeem(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    reward = next((r for r in REWARDS if r[0] == form.get("reward")), None)
    balance = db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                        .where(PointsLedger.user_id == user.id, PointsLedger.status == "granted"))
    if not reward:
        return _back("/c/points")
    if balance < reward[2]:
        flash(request, f"Lezmek {reward[2]} no9ta (3andek {balance}).", "err")
        return _back("/c/points")
    db.add(PointsLedger(user_id=user.id, amount=-reward[2], reason="reward", status="granted"))
    audit.log(db, "reward_redeemed", actor_id=user.id, reward=reward[0])
    db.commit()
    flash(request, f"Mabrouk! « {reward[1]} » — te5ou-ha men el point de collecte mte3ek.")
    return _back("/c/points")


# ------------------------------------------------------------------ referral

@router.get("/referral")
def referral(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    refs = db.execute(select(Referral, User).join(User, User.id == Referral.newcomer_id)
                      .where(Referral.sponsor_id == user.id).order_by(Referral.created_at.desc())).all()
    earned = db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                       .where(PointsLedger.user_id == user.id, PointsLedger.reason.in_(("referral", "duo"))))
    link = str(request.base_url).rstrip("/") + f"/auth/register?role=collector&ref={user.referral_code}"
    return page(request, db, user, "collector/referral.html", "referral", refs=refs, earned=earned, link=link,
                qr=qr_data_uri(link, 6))


# ------------------------------------------------------------------ card + QR

@router.get("/card")
def card(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    c = user.active_card
    return page(request, db, user, "collector/card.html", "card", card=c,
                qr=qr_data_uri(card_payload(c.code)) if c else None)


@router.get("/card/qr.png")
def card_qr(user: User = Depends(guard)):
    c = user.active_card
    return Response(qr_png(card_payload(c.code)) if c else b"", media_type="image/png")


# ------------------------------------------------------------------ financial services

@router.get("/services")
def services(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    partners = db.scalars(select(Partner)).all()
    consents = {c.partner_id: c for c in db.scalars(select(Consent).where(Consent.collector_id == user.id,
                                                                         Consent.revoked_at.is_(None)))}
    contrib = db.scalar(select(func.coalesce(func.sum(InsuranceContrib.millimes), 0))
                        .where(InsuranceContrib.user_id == user.id))
    snap = scoring.latest(db, user.id)
    return page(request, db, user, "collector/services.html", "services", partners=partners, consents=consents,
                contrib=contrib, offer=insights.advance_offer(db, user), snap=snap)


@router.post("/services/{action}", dependencies=[Depends(verify_csrf)])
async def services_action(action: str, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    if (r := _pin(request, db, user, form.get("pin", ""), "/c/services")):
        return r
    if action == "insurance":
        user.insurance_opt_in = not user.insurance_opt_in
        audit.log(db, "insurance_opt", actor_id=user.id, on=user.insurance_opt_in)
        msg = ("Assurance bel kilo mfa3la: 5 millimes 3la kol kilo." if user.insurance_opt_in
               else "Assurance bel kilo t7abset.")
    elif action == "advance":
        try:
            adv = insights.accept_advance(db, user)
        except ValueError as exc:
            flash(request, str(exc), "err")
            return _back("/c/services#tasbi9a")
        msg = f"Tasbi9a {adv.amount_millimes / 1000:.0f} DT dakhlet lel wallet. Titkhallas 20 % men kol bi3a."
    elif action == "consent":
        pid = int(form.get("partner_id", 0))
        cur = db.scalar(select(Consent).where(Consent.collector_id == user.id, Consent.partner_id == pid,
                                              Consent.revoked_at.is_(None)))
        if cur:
            cur.revoked_at = datetime.now()
            msg = "Consentement tna77a. El partenaire ma3adech ychouf profilek."
        else:
            db.add(Consent(collector_id=user.id, partner_id=pid, scope="score"))
            msg = "Consentement t3ta: el partenaire ynajjem ychouf score w historique mte3ek."
        audit.log(db, "consent_toggle", actor_id=user.id, target_type="partner", target_id=pid, on=not cur)
    else:
        return _back("/c/services")
    db.commit()
    flash(request, msg)
    return _back("/c/services")


# ------------------------------------------------------------------ hotspots

@router.get("/hotspots")
def hotspots(request: Request, mat: str = "", hour: str = "", user: User = Depends(guard),
             db: Session = Depends(get_db)):
    h = int(hour) if hour.isdigit() else None
    return page(request, db, user, "collector/hotspots.html", "services",
                zones=insights.hotspots(db, mat or None, h), mat=mat, hour=h)


# ------------------------------------------------------------------ voice assistant

@router.get("/voice")
def voice_page(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    return page(request, db, user, "collector/voice.html", "voice")


@router.post("/voice/parse", dependencies=[Depends(verify_csrf)])
async def voice_parse(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    mats = {m.code: m.id for m in db.scalars(select(Material))}
    from app.services.sales import prices as point_prices
    from app.models import CollectionPoint
    point = db.scalar(select(CollectionPoint).where(CollectionPoint.verified.is_(True)).order_by(CollectionPoint.id))
    pr = point_prices(db, point.id) if point else {}
    res = voice.parse(db, user, form.get("text", ""), {code: pr.get(mid) for code, mid in mats.items()})
    db.commit()
    return JSONResponse(res)


# ------------------------------------------------------------------ more: notifications, profile, help

@router.get("/more")
def more(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    notes = []
    for p in db.scalars(select(PointsLedger).where(PointsLedger.user_id == user.id)
                        .order_by(PointsLedger.created_at.desc()).limit(8)):
        what = {"sale": "No9at 3la bi3a", "referral": "Bonus parrainage", "duo": "Bonus duo", "reward": "Cadeau",
                "group": "Bonus groupe", "campaign": "Campagne", "point_onboard": "Bonus"}.get(p.reason, p.reason)
        notes.append((p.created_at, "gift", f"{what}: {'+' if p.amount > 0 else ''}{p.amount} no9ta"
                       + (" (en attente)" if p.status == "pending" else "")))
    for s in _pending_sales(db, user):
        notes.append((s.created_at, "scale", f"Bi3a {s.total_millimes / 1000:.2f} DT testanna confirmation mte3ek"))
    notes.sort(key=lambda n: n[0], reverse=True)
    return page(request, db, user, "collector/more.html", "more", notes=notes[:12])


@router.get("/{page_name}")
def alias(page_name: str):
    target = {"profile": "/c/more", "eco": "/c/points", "notifications": "/c/more"}.get(page_name, "/c")
    return _back(target)
