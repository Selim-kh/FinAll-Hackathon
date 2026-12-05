import csv
import io
from datetime import date, datetime
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, Response, StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role, verify_csrf
from app.i18n import t as tr
from app.models import Card, CollectionPoint, Material, PointPrice, Referral, Sale, SaleParticipant, User, Wallet
from app.security import hash_secret, valid_pin
from app.services import audit, insights
from app.services import sales as sales_svc
from app.services.accounts import (GOVERNORATES, AuthError, check_pin, is_adult, new_card_code, new_referral_code,
                                   normalize_phone)
from app.services.cards import card_payload, qr_data_uri, replace_card
from app.templating import flash, render

router = APIRouter(prefix="/p")
guard = require_role("point")
UPLOADS = Path(__file__).resolve().parent.parent / "static" / "uploads"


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
    return render(request, "point/dashboard.html", user=user, point=point, stats=stats, recent=recent, users=users,
                  flagged=flagged, nav="home")


# ------------------------------------------------------------------ POS: new sale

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
    if sale.status in ("confirmed", "flagged", "rejected"):
        return _back(f"/p/sale/{sale.id}/receipt")
    mats = sales_svc.materials(db)
    prices = sales_svc.prices(db, point.id)
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_([p.collector_id for p in sale.participants])))}
    return render(request, "point/sale.html", user=user, point=point, sale=sale, mats=mats, prices=prices,
                  people=people, mat_by_id={m.id: m for m in mats}, nav="sale")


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
            photo = form.get("photo")
            path = None
            if photo is not None and getattr(photo, "filename", ""):
                data = await photo.read()
                if data and len(data) < 6_000_000 and (photo.content_type or "").startswith("image/"):
                    UPLOADS.mkdir(parents=True, exist_ok=True)
                    ext = {"image/png": ".png", "image/webp": ".webp"}.get(photo.content_type, ".jpg")
                    name = f"{uuid4().hex}{ext}"
                    (UPLOADS / name).write_bytes(data)
                    path = f"/static/uploads/{name}"
            sales_svc.add_item(db, sale, int(form.get("material_id", 0)), kg, path)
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
            sales_svc.confirm_participant(db, sale, cid, "pin")
            if sales_svc.all_confirmed(sale):
                sales_svc.finalize(db, sale)
                db.commit()
                return _back(f"/p/sale/{sale.id}/receipt")
        elif action == "cancel":
            if sale.status in ("draft", "pending_confirmation"):
                sale.status = "rejected"
                audit.log(db, "sale_cancelled", actor_id=user.id, target_type="sale", target_id=sale.id)
                db.commit()
                flash(request, "Ticket tbattel.")
                return _back("/p")
        db.commit()
    except (sales_svc.SaleError, ValueError) as exc:
        db.rollback()
        flash(request, str(exc) if isinstance(exc, sales_svc.SaleError) else "Valeur mouch s7i7a.", "err")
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
    return render(request, "point/prices.html", user=user, point=point, rows=rows, nav="prices")


@router.post("/prices", dependencies=[Depends(verify_csrf)])
async def prices_save(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    point = _point(db, user)
    form = await request.form()
    for pp in db.scalars(select(PointPrice).where(PointPrice.point_id == point.id)):
        raw = form.get(f"price_{pp.material_id}")
        try:
            val = round(float(str(raw).replace(",", ".")) * 1000)
        except (TypeError, ValueError):
            continue
        if 0 < val <= 20_000 and val != pp.price_millimes_per_kg:
            pp.price_millimes_per_kg, pp.updated_at = val, datetime.now()
    audit.log(db, "prices_updated", actor_id=user.id, target_type="point", target_id=point.id)
    db.commit()
    flash(request, "Tarifet tsajjlou.")
    return _back("/p/prices")


# ------------------------------------------------------------------ history + CSV

def _history(db: Session, point: CollectionPoint, status: str = ""):
    stmt = select(Sale).where(Sale.point_id == point.id, Sale.status != "draft")
    if status:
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
