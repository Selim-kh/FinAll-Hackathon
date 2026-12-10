from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role, verify_csrf
from app.models import (AssistantAction, CollectionPoint, Consent, FraudAlert, InsuranceContrib, Material, Partner, PointsLedger,
                        Referral, Report, Sale, SaleParticipant, SavingsGoal, User, WalletTransaction)
from app.services import agent, audit, images, insights, scoring, voice
from app.services import sales as sales_svc
from app.services import wallet as wallet_svc
from app.services.accounts import AuthError, check_pin
from app.services.cards import card_payload, qr_data_uri, qr_png
from app.services.dashboard import collector_dashboard
from app.i18n import t as tr
from app.templating import flash, money_done, render

router = APIRouter(prefix="/c")
guard = require_role("collector")

# Milestone gifts: reached with points EARNED (lifetime). Claiming a gift never removes points:
# it is pure encouragement, the counter only goes up (and points never enter the financial score).
MILESTONES = [
    (100, "kit", "Kit Raskl: gants + gilet", "shield", "Te5ou-h men ay point de collecte"),
    (250, "bags", "10 sacs solides", "recycle", "3and el point mte3ek"),
    (500, "voucher10", "Bon d'achat 10 DT", "gift", "Supermarché partenaire (démo)"),
    (1000, "transport", "Abonnement transport 1 chhar", "map-pin", "Transtu / SNTRI (démo)"),
    (2000, "voucher50", "Bon d'achat 50 DT", "gift", "Supermarché partenaire (démo)"),
    (5000, "cart", "Charrette jdida", "store", "Sponsor (démo)"),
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
    from app.services import ratings
    if scoring.record(db, user, "Mise à jour (wa9t t3adda)"):  # e.g. a new active month: keep the card in step
        db.commit()
    return page(request, db, user, "collector/dashboard.html", "home", rp=ratings.pending(db, user),
                my_rating=ratings.summary(db, user.id))


@router.post("/rate/{sale_id}", dependencies=[Depends(verify_csrf)])
async def rate(sale_id: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    from app.services import ratings
    form = await request.form()
    try:
        stars = 0 if form.get("skip") else int(form.get("stars") or 0)
        if not form.get("skip") and not 1 <= stars <= 5:
            raise ratings.RatingError("A5tar bin 1 w 5 étoiles")
        ratings.rate(db, user, sale_id, stars, "" if form.get("skip") else form.get("comment", ""))
    except (ValueError, ratings.RatingError) as exc:
        flash(request, str(exc), "err")
        return _back("/c")
    db.commit()
    flash(request, "Ya3tik essa7a, el ta9yim tsajjel." if stars else "Ok, ba3d.")
    return _back("/c")


# ------------------------------------------------------------------ wallet (Flousi)

@router.get("/wallet")
def wallet(request: Request, tab: str = "withdraw", amount: str = "", provider: str = "", flow: str = "",
           period: str = "30", user: User = Depends(guard), db: Session = Depends(get_db)):
    from datetime import timedelta
    w = wallet_svc.get_wallet(db, user)
    every = db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == w.id)
                       .order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc())).all()
    # balance right after each operation (walk back from the current balance)
    after, run = {}, w.balance_millimes
    for t in every:
        after[t.id] = run
        run -= t.amount_millimes
    month = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_in = sum(t.amount_millimes for t in every if t.amount_millimes > 0 and t.created_at >= month)
    month_out = -sum(t.amount_millimes for t in every if t.amount_millimes < 0 and t.created_at >= month)
    days = {"7": 7, "30": 30, "90": 90}.get(period)
    txs = [t for t in every if (not days or t.created_at >= datetime.now() - timedelta(days=days))
           and (flow != "in" or t.amount_millimes > 0) and (flow != "out" or t.amount_millimes < 0)]
    p_in = sum(t.amount_millimes for t in txs if t.amount_millimes > 0)
    p_out = -sum(t.amount_millimes for t in txs if t.amount_millimes < 0)
    # money the points still owe me (« nkhalles ba3d »)
    owed = db.execute(select(Sale, CollectionPoint.name).join(SaleParticipant)
                      .join(CollectionPoint, CollectionPoint.id == Sale.point_id)
                      .where(SaleParticipant.collector_id == user.id, Sale.status == "confirmed",
                             Sale.paid.is_(False)).order_by(Sale.confirmed_at)).all()
    return page(request, db, user, "collector/wallet.html", "wallet", w=w, txs=txs[:200], tab=tab, amount=amount,
                provider=provider, month_in=month_in, month_out=month_out, providers=wallet_svc.BILL_PROVIDERS,
                operators=wallet_svc.OPERATORS, cap=wallet_svc.LEVEL1_CAP, after=after, flow=flow, period=period,
                p_in=p_in, p_out=p_out, owed=owed, n_all=len(txs))


@router.post("/wallet/{action}", dependencies=[Depends(verify_csrf)])
async def wallet_action(action: str, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    """Send / pay a bill / phone top-up. Cash withdrawal is NOT here: it happens at a collection point
    (the agent asks the PIN on his screen) or at the partner ATM (demo)."""
    form = await request.form()
    if action not in ("send", "bill", "topup"):
        return _back("/c/wallet")
    back = f"/c/wallet?tab={action}"
    if (r := _pin(request, db, user, form.get("pin", ""), back)):
        return r
    w = wallet_svc.get_wallet(db, user)
    before = w.balance_millimes
    try:
        amount = wallet_svc.parse_amount(form.get("amount", ""))
        lines = [("Montant", -amount)]
        if action == "send":
            target = wallet_svc.transfer(db, user, form.get("to", ""), amount)
            title = f"Ba3tht {amount / 1000:.2f} DT l {target.full_name}"
            lines = [(f"L {target.full_name}", -amount), ("Frais (1 %)", -wallet_svc.transfer_fee(amount))]
        elif action == "bill":
            wallet_svc.pay_bill(db, user, form.get("provider", ""), form.get("ref", ""), amount)
            title = f"Factourat {form.get('provider')} tkhalset"
            lines = [(f"Factoura {form.get('provider')}", -amount)]
        else:
            wallet_svc.topup(db, user, form.get("operator", ""), form.get("phone", ""), amount)
            title = f"Recharge {form.get('operator')} temmet"
            lines = [(f"Recharge {form.get('operator')}", -amount)]
        scoring.record(db, user, title)
        db.commit()
        main_tx = db.scalar(select(WalletTransaction).where(WalletTransaction.wallet_id == w.id,
                                                            WalletTransaction.type.in_(("bill", "topup", "transfer_out")))
                            .order_by(WalletTransaction.id.desc()))
        money_done(request, title, before, w.balance_millimes, lines,
                   receipt=f"/c/wallet/tx/{main_tx.id}/receipt.pdf" if main_tx else None)
    except wallet_svc.WalletError as exc:
        db.rollback()
        flash(request, str(exc), "err")
    return _back(back)


@router.get("/wallet/tx/{tx_id}/receipt.pdf")
def receipt_pdf(tx_id: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    """Reçu PDF of one wallet operation — only the owner of the wallet can download it."""
    from app.services import receipts
    w = wallet_svc.get_wallet(db, user)
    tx = db.get(WalletTransaction, tx_id)
    if not tx or tx.wallet_id != w.id:
        return Response(status_code=404)
    audit.log(db, "receipt_downloaded", actor_id=user.id, target_type="tx", target_id=tx.id)
    db.commit()
    return Response(receipts.transaction_pdf(db, user, tx), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="raskl-recu-{tx.id}.pdf"'})


# ------------------------------------------------------------------ sales (3amaliyeti)

def _pending_sales(db: Session, user: User):
    rows = db.scalars(select(Sale).join(SaleParticipant)
                      .where(SaleParticipant.collector_id == user.id, SaleParticipant.confirmed.is_(False),
                             Sale.status == "pending_confirmation").order_by(Sale.created_at.desc())).all()
    for s in rows:  # the point's wallet cannot pay everything: the collector chooses with his PIN
        s.short = sales_svc.shortfall(db, s)
        if s.short:
            point = db.get(CollectionPoint, s.point_id)
            s.point_balance = sales_svc.point_balance(db, point)
            s.blocked = bool(sales_svc.overdue_debts(db, point))
    return rows


@router.get("/sales")
def sales(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    history = db.scalars(select(Sale).join(SaleParticipant).where(SaleParticipant.collector_id == user.id,
                                                                  Sale.status != "draft")
                         .order_by(Sale.created_at.desc()).limit(50)).all()
    mats = {m.id: m for m in db.scalars(select(Material))}
    alerts = {a.sale_id: a for a in db.scalars(select(FraudAlert).where(FraudAlert.sale_id.in_([s.id for s in history])))}
    points = {p.id: p for p in db.scalars(select(CollectionPoint))}
    reported = set(db.scalars(select(Report.sale_id).where(Report.reporter_id == user.id)))
    return page(request, db, user, "collector/sales.html", "sales", history=history, pending=_pending_sales(db, user),
                mats=mats, alerts=alerts, points=points, reported=reported, reasons=REPORT_REASONS)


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
        if not sale or not any(p.collector_id == user.id for p in sale.participants):
            raise sales_svc.SaleError("Bi3a mouch mte3ek.")
        status = sales_svc.confirm(db, sale, user.id, "phone", form.get("fallback") or None)
        db.commit()
        if status == "confirmed" and not sale.paid:
            flash(request, f"Akkedt. El point ykhallsek el ba9i 9bal {sale.due_at:%d/%m %Hh} + prime d'attente.")
        else:
            flash(request, {"confirmed": "Akkedt el bi3a! Flousek w no9atek tbaddlou.",
                            "flagged": "El bi3a f vérification (TrustAI).",
                            "cancelled": "Ticket tbattel: emchi l point ekher. 7atta pénalité 3lik."}
                  .get(status, "Akkedt. Nestannew sa7bek."))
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


# ------------------------------------------------------------------ declare a sale (collector side)

REPORT_REASONS = {
    "not_paid": "Ma khallasnich",
    "wrong_weight": "Wazn ghalet",
    "fake_photo": "Taswira mzayfa",
    "no_material": "El matière mouch mawjouda",
    "behaviour": "Mou3amla khayba",
    "other": "7aja okhra",
}


@router.get("/declare")
def declare_page(request: Request, point: int = 0, user: User = Depends(guard), db: Session = Depends(get_db)):
    points = db.scalars(select(CollectionPoint).where(CollectionPoint.verified.is_(True))
                        .order_by(CollectionPoint.governorate != (user.governorate or ""), CollectionPoint.name)).all()
    tariffs = {p.id: sales_svc.prices(db, p.id) for p in points}
    chosen = point if any(p.id == point for p in points) else (points[0].id if points else 0)
    return page(request, db, user, "collector/declare.html", "declare", points=points, tariffs=tariffs,
                mats=sales_svc.materials(db), chosen=chosen)


@router.post("/ai/photo", dependencies=[Depends(verify_csrf)])
async def ai_photo(request: Request, user: User = Depends(guard)):
    """Live preview while declaring: what the AI sees in a photo (nothing is stored)."""
    import io

    from PIL import Image, ImageOps

    from app.services import material_ai
    form = await request.form()
    up = form.get("photo")
    data = await up.read() if up is not None and hasattr(up, "read") else b""
    if not data or len(data) > images.MAX_BYTES:
        return JSONResponse({"ok": False})
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except Exception:
        return JSONResponse({"ok": False})
    r = material_ai.predict(img)
    if not r:
        return JSONResponse({"ok": False})
    return JSONResponse({"ok": True, **r, "label": material_ai.LABELS[r["code"]]})


@router.post("/declare", dependencies=[Depends(verify_csrf)])
async def declare_submit(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    point = db.get(CollectionPoint, int(form.get("point_id") or 0))
    if not point:
        flash(request, "A5tar el point de collecte.", "err")
        return _back("/c/declare")
    try:
        lines = []
        for m in sales_svc.materials(db):
            raw = str(form.get(f"kg_{m.id}") or "").replace(",", ".").strip()
            kg = float(raw) if raw else 0
            if kg > 0:
                lines.append({"material_id": m.id, "kg": kg, "photo": await images.save_upload(form.get(f"photo_{m.id}"))})

        def num(k):
            try:
                return float(form.get(k)) if form.get(k) else None
            except ValueError:
                return None
        sale = sales_svc.declare(db, user, point, lines, form.get("note", ""), num("lat"), num("lng"),
                                 form.get("client_uuid") or None)
        db.commit()
    except (sales_svc.SaleError, images.PhotoError, ValueError) as exc:
        db.rollback()
        flash(request, str(exc) if not isinstance(exc, ValueError) or isinstance(exc, images.PhotoError)
              else "Wazn mouch s7i7.", "err")
        return _back("/c/declare")
    flash(request, f"Déclaration #{sale.id} tba3thet l {point.name}. Ki yjawbek, tjik notification hna.")
    return _back("/c/sales")


@router.post("/sales/{sale_id}/report", dependencies=[Depends(verify_csrf)])
async def sale_report(sale_id: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    sale = db.scalar(select(Sale).join(SaleParticipant)
                     .where(Sale.id == sale_id, SaleParticipant.collector_id == user.id))
    reason = form.get("reason")
    if not sale or reason not in REPORT_REASONS:
        flash(request, "A5tar sbab el signalement.", "err")
        return _back("/c/sales")
    owner = db.get(CollectionPoint, sale.point_id).owner_user_id
    if db.scalar(select(Report.id).where(Report.reporter_id == user.id, Report.sale_id == sale.id)):
        flash(request, "Deja 3malt signalement 3la el bi3a hedhi.", "err")
        return _back("/c/sales")
    db.add(Report(reporter_id=user.id, target_id=owner, sale_id=sale.id, reason=reason,
                  message=(form.get("message") or "").strip()[:400] or None))
    audit.log(db, "report_created", actor_id=user.id, target_type="sale", target_id=sale.id, reason=reason)
    db.commit()
    flash(request, "Signalement tba3eth. Équipe Raskl tchoufou w trod 3lik.")
    return _back("/c/sales")


# ------------------------------------------------------------------ score

@router.get("/score")
def score(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    from app.services import journal, ratings
    if scoring.record(db, user, "Mise à jour (wa9t t3adda)"):
        db.commit()
    res = scoring.compute(db, user)
    return page(request, db, user, "collector/score.html", "score", res=res, tiers=scoring.TIERS,
                conf_label=scoring.confidence_label(res["confidence"]), hist=scoring.history(db, user.id),
                my_rating=ratings.summary(db, user.id), jr=journal.build(db, user))


# ------------------------------------------------------------------ goals + coach

@router.get("/goals")
def goals(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    """Cha9a9ati: savings jars. Money put in a jar leaves the balance and is locked until the goal is reached."""
    goals = db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == user.id)
                       .order_by(SavingsGoal.status, SavingsGoal.created_at.desc())).all()
    active = next((g for g in goals if g.status == "active"), None)
    deposits = {}
    for t in db.scalars(select(WalletTransaction).where(WalletTransaction.ref_type == "goal",
                                                        WalletTransaction.ref_id.in_([g.id for g in goals] or [0]))
                        .order_by(WalletTransaction.created_at.desc())):
        deposits.setdefault(t.ref_id, []).append(t)
    from app.services import planner
    from app.services.accounts import GOALS
    plans = {g.id: planner.plan(db, user, g) for g in goals if g.status == "active"}
    main = GOALS.get(user.main_goal or "")
    # the objective chosen at signup: show its plan until a jar exists for it
    goal_kind = {"equipment": "cart", "family": "family", "house": "house", "health": "health"}.get(user.main_goal or "")
    has_main = main and any((g.title == main[1] or (goal_kind and g.kind == goal_kind))
                            and g.status in ("active", "done") for g in goals)
    main_plan = planner.plan(db, user, target=main[2]) if main and not has_main else None
    series = planner.weekly_income(db, user)
    monthly = round(sum(series) / len(series) * 4.345) if series else 0
    rates = planner.RATES.get(user.collector_profile or "main", planner.RATES["main"])
    return page(request, db, user, "collector/goals.html", "goals", goals=goals, deposits=deposits,
                plans=plans, main=main, main_plan=main_plan, monthly=monthly, rates=rates,
                kinds=wallet_svc.JAR_KINDS, w=wallet_svc.get_wallet(db, user))


@router.post("/goals", dependencies=[Depends(verify_csrf)])
async def goal_create(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    try:
        target = wallet_svc.parse_amount(form.get("target", ""))
        monthly = wallet_svc.parse_amount(form.get("monthly")) if form.get("monthly") else None
    except wallet_svc.WalletError as exc:
        flash(request, str(exc), "err")
        return _back("/c/goals")
    n_open = db.scalar(select(func.count(SavingsGoal.id)).where(SavingsGoal.user_id == user.id,
                                                                SavingsGoal.status == "active")) or 0
    if n_open >= 3:
        flash(request, "3andek deja 3 cha9a9at mafthou7in. Kammel we7da 9bal.", "err")
        return _back("/c/goals")
    kind = form.get("kind") if form.get("kind") in wallet_svc.JAR_KINDS else "other"
    title = (form.get("title") or "").strip()[:120] or wallet_svc.JAR_KINDS[kind][0]
    db.add(SavingsGoal(user_id=user.id, title=title, target_millimes=target, monthly_plan_millimes=monthly, kind=kind))
    audit.log(db, "goal_created", actor_id=user.id, title=title)
    db.commit()
    flash(request, f"Cha9a9a jdida: {title}. Kol dinar t7ottou fiha yetkhabba lel hadaf.")
    return _back("/c/goals")


@router.post("/goals/{goal_id}/{action}", dependencies=[Depends(verify_csrf)])
async def goal_action(goal_id: int, action: str, request: Request, user: User = Depends(guard),
                      db: Session = Depends(get_db)):
    form = await request.form()
    if (r := _pin(request, db, user, form.get("pin", ""), "/c/goals")):
        return r
    goal = db.get(SavingsGoal, goal_id)
    w = wallet_svc.get_wallet(db, user)
    before = w.balance_millimes
    try:
        if not goal or goal.user_id != user.id:
            raise wallet_svc.WalletError("Cha9a9a mouch mawjouda.")
        if action == "save":
            amt = wallet_svc.save_to_goal(db, user, goal, wallet_svc.parse_amount(form.get("amount", "")))
            real = scoring.is_real_goal(goal, datetime.now())
            title = (f"🎉 Wsolt l hadfek!{' +20 no9ta,' if real else ''} tnajjem tkassar el cha9a9a"
                     if goal.status == "done" else f"Khabbit {amt / 1000:.2f} DT f « {goal.title} »")
            lines = [(f"Cha9a9a: {goal.title}", -amt)]
        elif action == "break":
            amt = wallet_svc.break_goal(db, user, goal)
            title, lines = f"Kassart el cha9a9a « {goal.title} »", [("Men el cha9a9a", amt)]
        else:
            return _back("/c/goals")
        scoring.record(db, user, title.replace("🎉 ", ""))
        db.commit()
        money_done(request, title, before, w.balance_millimes, lines)
    except wallet_svc.WalletError as exc:
        db.rollback()
        flash(request, str(exc), "err")
    return _back("/c/goals")


# ------------------------------------------------------------------ points + rewards

def _earned(db: Session, user: User) -> int:
    return db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                     .where(PointsLedger.user_id == user.id, PointsLedger.status == "granted",
                            PointsLedger.amount > 0)) or 0


def gift_code(user: User, key: str) -> str:
    import hashlib
    return "RSK-" + hashlib.sha256(f"{user.id}:{key}:raskl".encode()).hexdigest()[:8].upper()


@router.get("/points")
def points(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    rows = db.scalars(select(PointsLedger).where(PointsLedger.user_id == user.id)
                      .order_by(PointsLedger.created_at.desc()).limit(40)).all()
    earned = _earned(db, user)
    pending = db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                        .where(PointsLedger.user_id == user.id, PointsLedger.status.in_(("pending", "locked"))))
    claimed = {r.ref_id: r for r in db.scalars(select(PointsLedger).where(PointsLedger.user_id == user.id,
                                                                          PointsLedger.reason == "gift"))}
    cur = [lv for lv in LEVELS if earned >= lv[2]][-1]
    nxt = next((lv for lv in LEVELS if lv[2] > earned), None)
    next_gift = next((m for m in MILESTONES if m[0] > earned), None)
    return page(request, db, user, "collector/points.html", "points", rows=rows, earned=earned, pending=pending,
                level=cur, next_level=nxt, milestones=MILESTONES, claimed=claimed, next_gift=next_gift,
                code=lambda key: gift_code(user, key), levels=LEVELS)


@router.post("/points/claim", dependencies=[Depends(verify_csrf)])
async def claim_gift(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    idx = next((i for i, m in enumerate(MILESTONES) if m[1] == form.get("gift")), None)
    if idx is None:
        return _back("/c/points")
    goal, key, name = MILESTONES[idx][:3]
    if _earned(db, user) < goal:
        flash(request, f"Mazel: lezmek {goal} no9ta (rba7t {_earned(db, user)}).", "err")
        return _back("/c/points")
    if db.scalar(select(PointsLedger.id).where(PointsLedger.user_id == user.id, PointsLedger.reason == "gift",
                                               PointsLedger.ref_id == idx)):
        flash(request, "Hedhi deja khdhitha.", "err")
        return _back("/c/points")
    db.add(PointsLedger(user_id=user.id, amount=0, reason="gift", ref_id=idx, status="granted"))  # 0: nothing spent
    audit.log(db, "gift_claimed", actor_id=user.id, gift=key)
    db.commit()
    flash(request, f"🎁 Mabrouk! « {name} » — code {gift_code(user, key)}. No9atek ma n9sitch.")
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


# ------------------------------------------------------------------ nearest points + do they pay well?

@router.get("/nearby")
def nearby(request: Request, lat: str = "", lng: str = "", user: User = Depends(guard),
           db: Session = Depends(get_db)):
    def f(v):
        try:
            return float(v)
        except ValueError:
            return None
    la, ln = f(lat), f(lng)
    rows = insights.nearby_points(db, la, ln, user.governorate)
    from app.services import ratings
    for r in rows:
        r["rating"] = ratings.summary(db, r["point"].owner_user_id)
        r["score"] = scoring.point_score(db, r["point"])["total"]
    return page(request, db, user, "collector/nearby.html", "nearby", rows=rows, located=la is not None,
                lat=la, lng=ln)


# ------------------------------------------------------------------ hotspots

@router.get("/hotspots")
def hotspots(request: Request, mat: str = "", hour: str = "", user: User = Depends(guard),
             db: Session = Depends(get_db)):
    h = int(hour) if hour.isdigit() else None
    return page(request, db, user, "collector/hotspots.html", "services",
                zones=insights.hotspots(db, mat or None, h), mat=mat, hour=h)


# ------------------------------------------------------------------ voice assistant

def _demo_prices(db: Session) -> dict:
    from app.models import CollectionPoint
    from app.services.sales import prices as point_prices
    mats = {m.code: m.id for m in db.scalars(select(Material))}
    point = db.scalar(select(CollectionPoint).where(CollectionPoint.verified.is_(True)).order_by(CollectionPoint.id))
    pr = point_prices(db, point.id) if point else {}
    return {code: pr.get(mid) for code, mid in mats.items()}


@router.get("/voice")
def voice_page(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    pending = {a.id: a for a in db.scalars(select(AssistantAction).where(AssistantAction.user_id == user.id,
                                                                         AssistantAction.status == "pending"))}
    log = []
    for m in agent.history(db, user, limit=20):
        meta = m.meta or {}
        acts = [a for a in meta.get("actions", []) if a.get("id") in pending]
        log.append({"me": m.role == "user", "text": m.text, "links": meta.get("links", []), "actions": acts})
    return page(request, db, user, "collector/voice.html", "voice", chat_log=log, llm=agent.llm_enabled())


@router.post("/voice/parse", dependencies=[Depends(verify_csrf)])
async def voice_parse(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    """Legacy endpoint: local intent classifier only."""
    form = await request.form()
    res = voice.parse(db, user, form.get("text", ""), _demo_prices(db))
    db.commit()
    return JSONResponse(res)


@router.post("/assistant/chat", dependencies=[Depends(verify_csrf)])
async def assistant_chat(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    res = agent.chat(db, user, form.get("text", ""), _demo_prices(db))
    db.commit()
    return JSONResponse(res)


@router.post("/assistant/confirm", dependencies=[Depends(verify_csrf)])
async def assistant_confirm(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    try:
        check_pin(db, user, form.get("pin", ""))
    except AuthError as exc:
        db.commit()  # keep the failed-PIN counter
        return JSONResponse({"ok": False, "error": tr(exc.key, request.session.get("lang", "darija"), **exc.kw)})
    try:
        msg = agent.confirm_action(db, user, int(form.get("action_id", 0) or 0))
        db.commit()
        return JSONResponse({"ok": True, "message": msg})
    except wallet_svc.WalletError as exc:
        db.rollback()
        return JSONResponse({"ok": False, "error": str(exc)})


@router.post("/assistant/cancel", dependencies=[Depends(verify_csrf)])
async def assistant_cancel(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    form = await request.form()
    agent.cancel_action(db, user, int(form.get("action_id", 0) or 0))
    db.commit()
    return JSONResponse({"ok": True})


@router.post("/assistant/reset", dependencies=[Depends(verify_csrf)])
async def assistant_reset(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    agent.reset(db, user)
    db.commit()
    return JSONResponse({"ok": True})


# ------------------------------------------------------------------ more: notifications, profile, help

@router.get("/more")
def more(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    notes = []
    for p in db.scalars(select(PointsLedger).where(PointsLedger.user_id == user.id)
                        .order_by(PointsLedger.created_at.desc()).limit(8)):
        what = {"sale": "No9at 3la bi3a", "referral": "Bonus parrainage", "duo": "Bonus duo", "reward": "Cadeau",
                "group": "Bonus groupe", "campaign": "Campagne", "point_onboard": "Bonus", "goal": "Hadaf twesel", "wait": "Stannit el khlas"}.get(p.reason, p.reason)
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
