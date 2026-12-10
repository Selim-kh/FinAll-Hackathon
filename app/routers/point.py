import csv
import io
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response, StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role, verify_csrf
from app.i18n import t as tr
from app.models import (Card, CollectionPoint, Material, PointPrice, PointsLedger, Referral, Report, Sale,
                        SaleParticipant, User, Wallet, WalletTransaction)
from app.security import hash_secret, valid_pin
from app.services import audit, images, insights, scoring
from app.services import wallet as wallet_svc
from app.services import sales as sales_svc
from app.services.accounts import (GOVERNORATES, WELCOME_POINTS, AuthError, check_pin, find_by_identifier, is_adult,
                                   new_card_code, new_referral_code, normalize_phone)
from app.services.cards import card_payload, qr_data_uri, replace_card
from app.templating import flash, money_done, render

router = APIRouter(prefix="/p")
guard = require_role("point")


def _back(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def _point(db: Session, user: User) -> CollectionPoint:
    point = db.scalar(select(CollectionPoint).where(CollectionPoint.owner_user_id == user.id))
    if not point:
        raise HTTPException(404, "Point de collecte introuvable")
    return point


def _verified(request: Request, point: CollectionPoint) -> RedirectResponse | None:
    if not point.verified:
        flash(request, "El point mazel ma tverifach men admin Raskl.", "err")
        return _back("/p")
    return None


def _sale(db: Session, point: CollectionPoint, sale_id: int) -> Sale:
    sale = db.get(Sale, sale_id)
    if not sale or sale.point_id != point.id:
        raise HTTPException(404, "Vente introuvable")
    return sale


# ------------------------------------------------------------------ dashboard

@router.get("")
def dashboard(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    stats = insights.point_stats(db, point)
    recent = db.scalars(select(Sale).where(Sale.point_id == point.id, Sale.status != "draft")
                        .order_by(Sale.created_at.desc()).limit(8)).all()
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(
        [p.collector_id for s in recent for p in s.participants])))}
    flagged = db.scalar(select(func.count(Sale.id)).where(Sale.point_id == point.id, Sale.status == "flagged"))
    sales_svc.note_overdue(db, point)  # a debt past its deadline is written in the score history, with the reason
    db.commit()
    from app.services import ratings
    loyalty = db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0)).where(
        PointsLedger.user_id == user.id, PointsLedger.reason == "loyalty")) or 0
    return render(request, "point/dashboard.html", user=user, point=point, stats=stats, recent=recent, users=users,
                  flagged=flagged, rp=ratings.pending(db, user), my_rating=ratings.summary(db, user.id),
                  ps=scoring.point_score(db, point), loyalty=loyalty, score_hist=scoring.history(db, user.id, 12)[::-1],
                  overdue=sales_svc.overdue_debts(db, point), nav="home")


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
        return _back("/p")
    db.commit()
    flash(request, "Ya3tik essa7a, el ta9yim tsajjel." if stars else "Ok, ba3d.")
    return _back("/p")


# ------------------------------------------------------------------ POS: new sale

@router.get("/sale/new")
def sale_start(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    return render(request, "point/sale_start.html", user=user, point=_point(db, user), active="sale")


@router.post("/sale/new", dependencies=[Depends(verify_csrf)])
async def sale_new(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    if (r := _verified(request, point)):
        return r
    form = await request.form()
    sale = sales_svc.create_draft(db, point, user, form.get("client_uuid") or None)
    if form.get("identifier"):
        try:
            sales_svc.add_participant(db, sale, form["identifier"])
        except sales_svc.SaleError as exc:
            flash(request, str(exc), "err")
    db.commit()
    return _back(f"/p/sale/{sale.id}")


@router.get("/sale/{sale_id}")
def sale_view(sale_id: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    sale = _sale(db, point, sale_id)
    if sale.status in ("confirmed", "flagged", "rejected", "cancelled"):
        return _back(f"/p/sale/{sale.id}/receipt")
    mats = sales_svc.materials(db)
    prices = sales_svc.prices(db, point.id)
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_([p.collector_id for p in sale.participants])))}
    return render(request, "point/sale.html", user=user, point=point, sale=sale, mats=mats, prices=prices,
                  people=people, mat_by_id={m.id: m for m in mats}, short=sales_svc.shortfall(db, sale),
                  balance=sales_svc.point_balance(db, point), blocked=bool(sales_svc.overdue_debts(db, point)),
                  wait_hours=sales_svc.WAIT_HOURS, nav="sale")


@router.post("/sale/{sale_id}/settle", dependencies=[Depends(verify_csrf)])
async def sale_settle(sale_id: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    sale = _sale(db, point, sale_id)
    form = await request.form()
    try:
        principal, fee = sales_svc.settle(db, sale, form.get("method", ""))
        for p in sale.participants:
            scoring.record(db, db.get(User, p.collector_id), f"Bi3a #{sale.id} tkhalset (+prime d'attente)")
        db.commit()
        flash(request, f"Bi3a #{sale.id} tkhalset ({form.get('method')}): {principal / 1000:.3f} DT + prime "
                       f"d'attente {fee / 1000:.3f} DT.")
    except sales_svc.SaleError as exc:
        db.rollback()
        flash(request, str(exc), "err")
    return _back(request.headers.get("referer") or "/p/history")


@router.post("/sale/{sale_id}/{action}", dependencies=[Depends(verify_csrf)])
async def sale_action(sale_id: int, action: str, request: Request, user: User = Depends(guard),
                      db: Session = Depends(get_db)):
    point = _point(db, user)
    sale = _sale(db, point, sale_id)
    form = await request.form()
    try:
        if action == "participant":
            c = sales_svc.add_participant(db, sale, form.get("identifier", ""))
            flash(request, f"{c.full_name} tzed lel ticket.")
        elif action == "remove-participant":
            sales_svc.remove_participant(db, sale, int(form.get("collector_id", 0)))
        elif action == "item":
            kg = float(str(form.get("kg", "0")).replace(",", "."))
            saved = await images.save_upload(form.get("photo"))
            item = sales_svc.add_item(db, sale, int(form.get("material_id", 0)), kg, saved[0] if saved else None)
            item.photo_hash = saved[1] if saved else None
            images.tag_item(item)
        elif action == "remove-item":
            sales_svc.remove_item(db, sale, int(form.get("item_id", 0)))
        elif action == "submit":
            sales_svc.submit(db, sale, form.get("payment_method", "wallet"))
        elif action == "confirm":
            cid = int(form.get("collector_id", 0))
            collector = db.get(User, cid)
            try:
                check_pin(db, collector, form.get("pin", ""))
            except AuthError as exc:
                flash(request, f"{collector.first_name}: {tr(exc.key, 'darija', **exc.kw)}", "err")
                return _back(f"/p/sale/{sale.id}")
            status = sales_svc.confirm(db, sale, cid, "pin", form.get("fallback") or None)
            if status in ("confirmed", "flagged", "cancelled"):
                db.commit()
                if status == "cancelled":
                    flash(request, "El barbech mcha l point ekher: ticket tbattel (bla pénalité 3lih).", "err")
                return _back(f"/p/sale/{sale.id}/receipt")
        elif action == "cancel":
            # a cancelled ticket is NOT a rejection: it never counts against the collector's reliability
            sales_svc.cancel(db, sale, user.id, "Ticket mbattel men el point.")
            db.commit()
            flash(request, "Ticket tbattel.")
            return _back("/p")
        db.commit()
    except (sales_svc.SaleError, images.PhotoError, ValueError) as exc:
        db.rollback()
        flash(request, str(exc) if isinstance(exc, (sales_svc.SaleError, images.PhotoError)) else "Valeur mouch s7i7a.",
              "err")
    return _back(f"/p/sale/{sale.id}")


@router.get("/sale/{sale_id}/status")
def sale_status(sale_id: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    """Polled while waiting for phone confirmations: refresh the page when something changed."""
    point = _point(db, user)
    sale = _sale(db, point, sale_id)
    done = sum(1 for p in sale.participants if p.confirmed)
    if str(done) != request.query_params.get("done") or sale.status != "pending_confirmation":
        return Response(status_code=204, headers={"HX-Refresh": "true"})
    return Response(status_code=204)


@router.get("/sale/{sale_id}/receipt")
def receipt(sale_id: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    sale = _sale(db, point, sale_id)
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_([p.collector_id for p in sale.participants])))}
    mats = {m.id: m for m in sales_svc.materials(db)}
    total_kg = sum(i.weight_g for i in sale.items) / 1000
    return render(request, "point/receipt.html", user=user, point=point, sale=sale, people=people, mats=mats,
                  qr=qr_data_uri(f"RASKL-TICKET:{sale.client_uuid}", 5), total_kg=total_kg,
                  insurance=round(sales_svc.INSURANCE_MILLIMES_PER_KG * total_kg), nav="sale")


# ------------------------------------------------------------------ collectors: register without a phone, cards

@router.get("/collectors")
def collectors(request: Request, q: str = "", user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    stmt = select(User).where(User.role == "collector")
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.outerjoin(Card, Card.user_id == User.id).where(
            or_(User.full_name.ilike(like), User.phone.like(f"%{normalize_phone(q) or q}%"), Card.code.ilike(like)))
    else:  # collectors who sold here
        stmt = stmt.where(User.id.in_(select(SaleParticipant.collector_id).join(Sale).where(Sale.point_id == point.id)))
    rows = db.scalars(stmt.distinct().order_by(User.full_name).limit(60)).all()
    return render(request, "point/collectors.html", user=user, point=point, rows=rows, q=q, nav="collectors")


@router.get("/collectors/search")
def collectors_search(request: Request, q: str = "", identifier: str = "", user: User = Depends(guard),
                      db: Session = Depends(get_db)):
    """HTMX live search used in the POS."""
    q = q or identifier
    rows = []
    if len(q.strip()) >= 2:
        like = f"%{q.strip()}%"
        rows = db.scalars(select(User).outerjoin(Card, Card.user_id == User.id)
                          .where(User.role == "collector", or_(User.full_name.ilike(like), User.phone.like(like),
                                                               Card.code.ilike(like)))
                          .distinct().limit(6)).all()
    return render(request, "point/_search.html", rows=rows)


@router.get("/collectors/new")
def collector_new(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    return render(request, "point/collector_new.html", user=user, point=point, governorates=GOVERNORATES,
                  data={"governorate": point.governorate}, nav="new", next=request.query_params.get("next", ""))


@router.post("/collectors/new", dependencies=[Depends(verify_csrf)])
async def collector_create(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    if (r := _verified(request, point)):
        return r
    form = dict(await request.form())
    err = None
    name = (form.get("full_name") or "").strip()
    phone = normalize_phone(form.get("phone", "")) or None
    try:
        birth = date.fromisoformat(form.get("birth_date") or "")
    except ValueError:
        birth = None
    ref = (form.get("referral_code") or "").strip().upper()
    sponsor = db.scalar(select(User).where(User.referral_code == ref)) if ref else None
    if len(name) < 3:
        err = "Ekteb el esm kemel."
    elif len((form.get("id_doc_number") or "").strip()) < 6:
        err = "Noumrou el pièce d'identité (CIN) lezem."
    elif not birth or not is_adult(birth):
        err = "Lezem ykoun 18 sna walla akther (el mineurs ma 3andhomch compte)."
    elif phone and (len(phone) != 8 or db.scalar(select(User.id).where(User.phone == phone))):
        err = "Noumrou telifoun mouch s7i7 walla mesta3mel."
    elif ref and not sponsor:
        err = "Code parrainage mouch mawjoud."
    elif not valid_pin(form.get("pin", "")) or form.get("pin") != form.get("pin_confirm"):
        err = "El barbech lezem yekteb PIN (4–6 ar9am) marrtin kifkif."
    elif form.get("governorate") not in GOVERNORATES:
        err = "A5tar el wilaya."
    if err:
        flash(request, err, "err")
        return render(request, "point/collector_new.html", user=user, point=point, governorates=GOVERNORATES,
                      data=form, nav="new", next=form.get("next", ""))
    c = User(role="collector", full_name=name, phone=phone, pin_hash=hash_secret(form["pin"]), birth_date=birth,
             id_doc_number=form["id_doc_number"].strip(), id_verified=True, governorate=form["governorate"],
             referral_code=new_referral_code(db), referred_by_id=sponsor.id if sponsor else None)
    db.add(c)
    db.flush()
    db.add(Wallet(user_id=c.id))
    card = Card(code=new_card_code(db), user_id=c.id, issued_by_point_id=point.id)
    db.add(card)
    db.add(PointsLedger(user_id=c.id, amount=WELCOME_POINTS, reason="welcome", status="locked"))
    if sponsor:
        db.add(Referral(sponsor_id=sponsor.id, newcomer_id=c.id, type="individual"))
    audit.log(db, "collector_registered_by_point", actor_id=user.id, target_type="user", target_id=c.id)
    db.commit()
    flash(request, f"Compte {c.full_name} t3mel. Carte {card.code} prête à imprimer.")
    nxt = form.get("next")
    if nxt and nxt.isdigit():  # came from a POS ticket (duo with a newcomer)
        sale = db.get(Sale, int(nxt))
        if sale and sale.point_id == point.id and sale.status == "draft":
            sales_svc.add_participant(db, sale, card.code)
            db.commit()
            return _back(f"/p/sale/{sale.id}")
    return _back(f"/p/cards/{card.code}/print")


@router.get("/cards/{code}/print")
def card_print(code: str, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    card = db.scalar(select(Card).where(Card.code == code))
    if not card:
        raise HTTPException(404)
    return render(request, "point/card_print.html", user=user, point=point, card=card, holder=card.user,
                  qr=qr_data_uri(card_payload(card.code)), nav="collectors")


@router.post("/cards/{code}/replace", dependencies=[Depends(verify_csrf)])
def card_replace(code: str, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    card = db.scalar(select(Card).where(Card.code == code, Card.active.is_(True)))
    if not card:
        flash(request, "Carte mouch active.", "err")
        return _back("/p/collectors")
    new = replace_card(db, card, point.id, user)
    db.commit()
    flash(request, f"Carte {code} msakra. Carte jdida {new.code} — el historique yo93ed.")
    return _back(f"/p/cards/{new.code}/print")


# ------------------------------------------------------------------ prices

@router.get("/prices")
def prices_page(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    rows = db.execute(select(PointPrice, Material).join(Material).where(PointPrice.point_id == point.id)
                      .order_by(Material.id)).all()
    # what the other points pay: a point sets its own price, the market tells it if collectors will come
    market = {m: (lo, avg, hi) for m, lo, avg, hi in db.execute(
        select(PointPrice.material_id, func.min(PointPrice.price_millimes_per_kg),
               func.avg(PointPrice.price_millimes_per_kg), func.max(PointPrice.price_millimes_per_kg))
        .where(PointPrice.point_id != point.id).group_by(PointPrice.material_id))}
    return render(request, "point/prices.html", user=user, point=point, rows=rows, market=market, nav="prices")


@router.post("/prices", dependencies=[Depends(verify_csrf)])
async def prices_save(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    form = await request.form()
    bad = []
    for pp in db.scalars(select(PointPrice).where(PointPrice.point_id == point.id)):
        raw = form.get(f"price_{pp.material_id}")
        try:
            val = round(float(str(raw).replace(",", ".")) * 1000)
        except (TypeError, ValueError):
            bad.append(pp.material_id)
            continue
        if not 0 < val <= 20_000:
            bad.append(pp.material_id)
        elif val != pp.price_millimes_per_kg:
            pp.price_millimes_per_kg, pp.updated_at = val, datetime.now()
    audit.log(db, "prices_updated", actor_id=user.id, target_type="point", target_id=point.id)
    db.commit()
    flash(request, "Tarifet tsajjlou." + (f" {len(bad)} ghalta (bin 0,001 w 20 DT/kg) — ma tbaddlouch." if bad else ""))
    return _back("/p/prices")


# ------------------------------------------------------------------ history + CSV

def _history(db: Session, point: CollectionPoint, status: str = ""):
    stmt = select(Sale).where(Sale.point_id == point.id, Sale.status != "draft")
    if status == "unpaid":
        stmt = stmt.where(Sale.status == "confirmed", Sale.paid.is_(False))
    elif status:
        stmt = stmt.where(Sale.status == status)
    return db.scalars(stmt.order_by(Sale.created_at.desc()).limit(300)).all()


@router.get("/history")
def history(request: Request, status: str = "", user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    rows = _history(db, point, status)
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(
        [p.collector_id for s in rows for p in s.participants])))}
    return render(request, "point/history.html", user=user, point=point, rows=rows, users=users, status=status,
                  nav="history")


@router.get("/history.csv")
def history_csv(user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    rows = _history(db, point)
    mats = {m.id: m.code for m in sales_svc.materials(db)}
    users = {u.id: u for u in db.scalars(select(User).where(User.role == "collector"))}
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["ticket", "date", "statut", "collecteurs", "matières", "kg", "total_DT", "paiement", "risque"])
    for s in rows:
        w.writerow([s.id, s.created_at.strftime("%Y-%m-%d %H:%M"), s.status,
                    " + ".join(users[p.collector_id].full_name for p in s.participants if p.collector_id in users),
                    ", ".join(f"{mats[i.material_id]}:{i.weight_g / 1000:g}" for i in s.items),
                    f"{sum(i.weight_g for i in s.items) / 1000:g}", f"{s.total_millimes / 1000:.3f}",
                    s.payment_method or "", s.risk_level or ""])
    return StreamingResponse(iter(["﻿" + buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename=raskl-{point.id}-ventes.csv"})


# ------------------------------------------------------------------ inbox: sales declared by collectors

REPORT_REASONS = {"fake_photo": "Taswira mzayfa", "no_material": "El matière mouch mawjouda",
                  "wrong_weight": "Wazn mbalagh fih", "behaviour": "Mou3amla khayba", "other": "7aja okhra"}


@router.get("/inbox/ping")
def inbox_ping(user: User = Depends(guard), db: Session = Depends(get_db)):
    """Polled every 5 s by the point screens: how many declarations wait, and who sent the latest one."""
    point = _point(db, user)
    rows = db.scalars(select(Sale).where(Sale.point_id == point.id, Sale.status == "declared")
                      .order_by(Sale.created_at.desc())).all()
    last = None
    if rows:
        s = rows[0]
        who = db.get(User, s.participants[0].collector_id) if s.participants else None
        kg = sum(i.weight_g for i in s.items) / 1000
        last = f"{who.full_name if who else '?'} · {kg:.1f} kg · ~{s.total_millimes / 1000:.2f} DT"
    return JSONResponse({"count": len(rows), "last": last})


@router.get("/inbox")
def inbox(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    rows = db.scalars(select(Sale).where(Sale.point_id == point.id, Sale.status == "declared")
                      .order_by(Sale.created_at)).all()
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_(
        [p.collector_id for s in rows for p in s.participants])))}
    mats = {m.id: m for m in sales_svc.materials(db)}
    from app.services import ratings
    return render(request, "point/inbox.html", user=user, point=point, rows=rows, people=people, mats=mats,
                  stars=ratings.summaries(db, people),
                  balance=wallet_svc.get_wallet(db, user).balance_millimes, reasons=REPORT_REASONS, nav="inbox")


@router.post("/inbox/{sale_id}/{action}", dependencies=[Depends(verify_csrf)])
async def inbox_action(sale_id: int, action: str, request: Request, user: User = Depends(guard),
                       db: Session = Depends(get_db)):
    point = _point(db, user)
    sale = _sale(db, point, sale_id)
    form = await request.form()
    try:
        if action == "accept":
            weights = {}
            for it in sale.items:
                raw = str(form.get(f"kg_{it.id}", "")).replace(",", ".").strip()
                weights[it.id] = float(raw) if raw else -1
            sales_svc.accept_declared(db, sale, user, weights, form.get("payment_method", ""))
            db.commit()
            flash(request, "Mriguel. Tawa el barbech yakked bel PIN (3la telifounou walla 3la écran hedha).")
            return _back(f"/p/sale/{sale.id}")
        if action in ("refuse", "report"):
            reason = form.get("reason", "")
            label = REPORT_REASONS.get(reason, form.get("message") or "")
            sales_svc.refuse_declared(db, sale, user, form.get("message") or label)
            if action == "report":
                if reason not in REPORT_REASONS:
                    raise sales_svc.SaleError("A5tar sbab el signalement.")
                db.add(Report(reporter_id=user.id, target_id=sale.participants[0].collector_id, sale_id=sale.id,
                              reason=reason, message=(form.get("message") or "").strip()[:400] or None))
                audit.log(db, "report_created", actor_id=user.id, target_type="sale", target_id=sale.id, reason=reason)
            db.commit()
            flash(request, "Déclaration refusée" + (" w signalement tba3eth lel admin." if action == "report" else "."))
            return _back("/p/inbox")
    except (sales_svc.SaleError, ValueError) as exc:
        db.rollback()
        flash(request, str(exc) if isinstance(exc, sales_svc.SaleError) else "Wazn mouch s7i7.", "err")
    return _back("/p/inbox")




# ------------------------------------------------------------------ point wallet = cash-in / cash-out agent

@router.get("/wallet")
def wallet_page(request: Request, tab: str = "cashin", user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    w = wallet_svc.get_wallet(db, user)
    txs = db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == w.id)
                     .order_by(WalletTransaction.created_at.desc(), WalletTransaction.id.desc()).limit(40)).all()
    debt = sales_svc.unpaid_debt(db, point.id)
    db.commit()
    return render(request, "point/wallet.html", user=user, point=point, wallet=w, txs=txs, tab=tab, debt=debt,
                  balance=w.balance_millimes,
                  nav="wallet")


@router.post("/wallet/{action}", dependencies=[Depends(verify_csrf)])
async def wallet_action(action: str, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    form = await request.form()
    back = f"/p/wallet?tab={action}"
    pw = wallet_svc.get_wallet(db, user)
    before = pw.balance_millimes
    try:
        amount = wallet_svc.parse_amount(form.get("amount", ""))
        if action == "recharge":
            wallet_svc.point_recharge(db, user, amount)
            msg = f"Wallet el point tzad {amount / 1000:.2f} DT (simulé)."
        elif action in ("cashin", "cashout"):
            if (r := _verified(request, point)):
                return r
            collector = find_by_identifier(db, form.get("identifier", ""))
            if not collector or collector.role != "collector":
                raise wallet_svc.WalletError("Ma l9inech el barbech (carte walla telifoun).")
            try:
                check_pin(db, collector, form.get("pin", ""))
            except AuthError as exc:
                db.commit()  # keep the failed-PIN counter
                flash(request, f"{collector.first_name}: {tr(exc.key, 'darija', **exc.kw)}", "err")
                return _back(back)
            if action == "cashin":
                wallet_svc.cash_in(db, user, collector, amount)
                msg = f"Dépôt: {collector.first_name} 3tak {amount / 1000:.2f} DT cash"
                lines = [(f"L wallet {collector.first_name}", -amount)]
            else:
                wallet_svc.cash_out(db, user, collector, amount)
                msg = f"Retrait: a3ti {collector.first_name} {amount / 1000:.2f} DT cash"
                lines = [(f"Men wallet {collector.first_name}", amount)]
        else:
            return _back("/p/wallet")
        if action == "recharge":
            lines = [("Recharge (simulée)", amount)]
        else:
            scoring.record(db, collector, f"{'Dépôt' if action == 'cashin' else 'Retrait'} cash {amount / 1000:.2f} DT")
        if action in ("recharge", "cashout"):  # money came in: debts to collectors are paid first
            for s, principal, fee in sales_svc.auto_settle(db, point):
                lines.append((f"Dette bi3a #{s.id} (+prime)", -(principal + fee)))
                msg += f" · dette #{s.id} tkhalset"
        db.commit()
        money_done(request, msg, before, pw.balance_millimes, lines)
    except wallet_svc.WalletError as exc:
        db.rollback()
        flash(request, str(exc), "err")
    return _back(back)


# ------------------------------------------------------------------ the agent's own card

@router.get("/card")
def my_card(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    card = db.scalar(select(Card).where(Card.user_id == user.id, Card.active.is_(True)))
    if not card:  # older accounts: issue the agent card now
        card = Card(code=new_card_code(db, "P"), user_id=user.id, issued_by_point_id=point.id)
        db.add(card)
        db.commit()
    return render(request, "point/card_print.html", user=user, point=point, card=card, holder=user,
                  qr=qr_data_uri(card_payload(card.code)), nav="card")
