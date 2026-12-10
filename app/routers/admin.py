"""Raskl admin back office: KPIs, TrustAI queue, point verification, users, governorates, campaigns, audit."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role, verify_csrf
from app.models import (AuditLog, Campaign, CollectionPoint, Consent, FraudAlert, Material, PointsLedger, Report,
                        Sale, SaleItem, SaleParticipant, User, VoiceLog, Wallet)
from app.services import audit, insights, scoring
from app.services import sales as sales_svc
from app.services.accounts import GOVERNORATES
from app.templating import flash, render

router = APIRouter(prefix="/admin")
guard = require_role("admin")


def _back(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


# ------------------------------------------------------------------ KPIs

@router.get("")
def dashboard(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    now = datetime.now()
    since30 = now - timedelta(days=30)
    count = lambda stmt: db.scalar(stmt) or 0  # noqa: E731
    confirmed = (Sale.status == "confirmed")
    kpi = {
        "collectors": count(select(func.count(User.id)).where(User.role == "collector")),
        "active": count(select(func.count(func.distinct(SaleParticipant.collector_id))).join(Sale)
                        .where(confirmed, Sale.confirmed_at >= since30)),
        "points": count(select(func.count(CollectionPoint.id)).where(CollectionPoint.verified.is_(True))),
        "points_pending": count(select(func.count(CollectionPoint.id)).where(CollectionPoint.verified.is_(False))),
        "sales30": count(select(func.count(Sale.id)).where(confirmed, Sale.confirmed_at >= since30)),
        "dt30": count(select(func.sum(Sale.total_millimes)).where(confirmed, Sale.confirmed_at >= since30)),
        "kg30": count(select(func.sum(SaleItem.weight_g)).join(Sale, Sale.id == SaleItem.sale_id)
                      .where(confirmed, Sale.confirmed_at >= since30)) / 1000,
        "wallet": count(select(func.sum(Wallet.balance_millimes))),
        "alerts": count(select(func.count(FraudAlert.id)).where(FraudAlert.status.in_(("open", "contested")))),
        "consents": count(select(func.count(Consent.id)).where(Consent.revoked_at.is_(None))),
        "voice": count(select(func.count(VoiceLog.id))),
        "voice_ok": count(select(func.count(VoiceLog.id)).where(VoiceLog.ok.is_(True))),
    }
    days, per_day = [], []
    for i in range(13, -1, -1):
        d0 = (now - timedelta(days=i)).replace(hour=0, minute=0, second=0, microsecond=0)
        days.append(d0.strftime("%d/%m"))
        per_day.append(count(select(func.sum(Sale.total_millimes))
                             .where(confirmed, Sale.confirmed_at >= d0, Sale.confirmed_at < d0 + timedelta(days=1)))
                       / 1000)
    by_mat = db.execute(select(Material.name_darija, func.sum(SaleItem.weight_g))
                        .join(SaleItem, SaleItem.material_id == Material.id).join(Sale, Sale.id == SaleItem.sale_id)
                        .where(confirmed, Sale.confirmed_at >= since30).group_by(Material.name_darija)).all()
    risk = dict(db.execute(select(Sale.risk_level, func.count(Sale.id)).where(Sale.risk_level.is_not(None))
                           .group_by(Sale.risk_level)).all())
    top_points = db.execute(select(CollectionPoint.name, func.sum(Sale.total_millimes), func.count(Sale.id))
                            .join(Sale, Sale.point_id == CollectionPoint.id)
                            .where(confirmed, Sale.confirmed_at >= since30)
                            .group_by(CollectionPoint.name).order_by(func.sum(Sale.total_millimes).desc())
                            .limit(5)).all()
    alerts = db.scalars(select(FraudAlert).where(FraudAlert.status.in_(("open", "contested")))
                        .order_by(FraudAlert.created_at.desc()).limit(4)).all()
    kpi["pending_points"] = kpi["points_pending"]
    wd = watch_data(db)
    return render(request, "admin/dashboard.html", user=user, nav="home", kpi=kpi, days=days, per_day=per_day, wd=wd,
                  by_mat=[(n, (g or 0) / 1000) for n, g in by_mat], risk=risk, top_points=top_points,
                  alerts=alerts, ranking=insights.governorate_ranking(db)[:5])


# ------------------------------------------------------------------ watch-list: nothing slips by

def watch_data(db: Session) -> dict:
    from app.models import Referral
    now = datetime.now()
    dups = insights.duplicate_photos(db)
    idle = insights.idle_points(db)
    pts = db.scalars(select(CollectionPoint).where(CollectionPoint.verified.is_(True))).all()
    pscores = sorted(((p, scoring.point_score(db, p)) for p in pts), key=lambda x: x[1]["total"])
    debts = [(p, s["rep"]) for p, s in pscores if s["rep"]["unpaid"]]
    refs = db.scalars(select(Referral)).all()
    stale = [r for r in refs if r.status == "pending" and r.created_at < now - timedelta(days=30)]
    per_sponsor = {}
    for r in refs:
        per_sponsor.setdefault(r.sponsor_id, []).append(r)
    # sponsors who bring many people that never sell: possible fake accounts for the bonus
    odd = [(db.get(User, sid), len(rs), sum(1 for r in rs if r.status == "granted")) for sid, rs in per_sponsor.items()
           if len(rs) >= 3 and sum(1 for r in rs if r.status == "granted") / len(rs) < 0.34]
    return {"dups": dups, "idle": idle, "pscores": pscores, "debts": debts,
            "refs": {"total": len(refs), "granted": sum(1 for r in refs if r.status == "granted"),
                     "pending": sum(1 for r in refs if r.status == "pending"), "stale": stale, "odd": odd},
            "reports_open": db.scalar(select(func.count(Report.id)).where(Report.status == "open")) or 0}


@router.get("/watch")
def watch(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    w = watch_data(db)
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_([r.newcomer_id for r in w["refs"]["stale"]])))}
    return render(request, "admin/watch.html", user=user, nav="watch", w=w, people=people)


# ------------------------------------------------------------------ TrustAI queue

@router.get("/fraud")
def fraud(request: Request, status: str = "pending", user: User = Depends(guard), db: Session = Depends(get_db)):
    stmt = select(FraudAlert)
    if status == "pending":
        stmt = stmt.where(FraudAlert.status.in_(("open", "contested")))
    elif status:
        stmt = stmt.where(FraudAlert.status == status)
    alerts = db.scalars(stmt.order_by(FraudAlert.created_at.desc()).limit(100)).all()
    sales = {s.id: s for s in db.scalars(select(Sale).where(Sale.id.in_([a.sale_id for a in alerts])))}
    pids = {p.collector_id for s in sales.values() for p in s.participants}
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_(pids)))}
    points = {p.id: p for p in db.scalars(select(CollectionPoint))}
    mats = {m.id: m for m in sales_svc.materials(db)}
    return render(request, "admin/fraud.html", user=user, nav="fraud", alerts=alerts, sales=sales, people=people,
                  points=points, mats=mats, status=status)


@router.post("/fraud/{sale_id}/{decision}", dependencies=[Depends(verify_csrf)])
async def fraud_review(sale_id: int, decision: str, request: Request, user: User = Depends(guard),
                       db: Session = Depends(get_db)):
    sale = db.get(Sale, sale_id)
    if not sale:
        raise HTTPException(404)
    note = ((await request.form()).get("note") or "")[:300]
    try:
        sales_svc.review(db, sale, user, decision, note)
        db.commit()
        flash(request, f"Vente #{sale.id}: {'validée et payée' if decision == 'validate' else 'rejetée'}.")
    except sales_svc.SaleError as e:
        db.rollback()
        flash(request, str(e), "err")
    return _back("/admin/fraud")


# ------------------------------------------------------------------ points

@router.get("/points")
def points(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    rows = db.scalars(select(CollectionPoint).order_by(CollectionPoint.verified, CollectionPoint.created_at.desc())).all()
    owners = {u.id: u for u in db.scalars(select(User).where(User.role == "point"))}
    stats = {p.id: insights.point_stats(db, p) for p in rows if p.verified}
    pscore = {p.id: scoring.point_score(db, p) for p in rows if p.verified}
    return render(request, "admin/points.html", user=user, nav="points", rows=rows, owners=owners, stats=stats,
                  pscore=pscore)


@router.post("/points/{point_id}/{action}", dependencies=[Depends(verify_csrf)])
def point_action(point_id: int, action: str, request: Request, user: User = Depends(guard),
                 db: Session = Depends(get_db)):
    p = db.get(CollectionPoint, point_id)
    if not p or action not in ("verify", "suspend"):
        raise HTTPException(404)
    p.verified = action == "verify"
    p.documents_ok = p.documents_ok or action == "verify"
    p.verified_by_admin_id = user.id if p.verified else None
    audit.log(db, f"point_{action}", actor_id=user.id, target_type="point", target_id=p.id)
    db.commit()
    flash(request, f"{p.name}: {'vérifié ✓ — ynajjem ysajjel bi3at' if p.verified else 'suspendu'}.")
    return _back("/admin/points")


# ------------------------------------------------------------------ reports (signalements)

REPORT_PENALTY = 50  # points cut from the target when a report is founded


@router.get("/reports")
def reports(request: Request, status: str = "open", user: User = Depends(guard), db: Session = Depends(get_db)):
    from app.routers.collector import REPORT_REASONS
    stmt = select(Report).order_by(Report.created_at.desc())
    if status:
        stmt = stmt.where(Report.status == status)
    rows = db.scalars(stmt.limit(200)).all()
    ids = {r.reporter_id for r in rows} | {r.target_id for r in rows}
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}
    sales = {s.id: s for s in db.scalars(select(Sale).where(Sale.id.in_([r.sale_id for r in rows if r.sale_id])))}
    history = {uid: dict(db.execute(select(Report.status, func.count(Report.id)).where(Report.target_id == uid)
                                    .group_by(Report.status)).all()) for uid in {r.target_id for r in rows}}
    return render(request, "admin/reports.html", user=user, nav="reports", rows=rows, people=people, sales=sales,
                  history=history, status=status, reasons=REPORT_REASONS, penalty=REPORT_PENALTY)


@router.post("/reports/{rid}/{decision}", dependencies=[Depends(verify_csrf)])
async def report_decide(rid: int, decision: str, request: Request, user: User = Depends(guard),
                        db: Session = Depends(get_db)):
    r = db.get(Report, rid)
    if not r or decision not in ("founded", "unfounded"):
        raise HTTPException(404)
    if r.status != "open":
        flash(request, "Signalement deja traité.", "err")
        return _back("/admin/reports")
    r.status, r.decided_by, r.decided_at = decision, user.id, datetime.now()
    if decision == "founded":
        r.points_cut = REPORT_PENALTY
        db.add(PointsLedger(user_id=r.target_id, amount=-REPORT_PENALTY, reason="report_sanction", ref_id=r.id))
    note = ((await request.form()).get("note") or "").strip()[:200]
    audit.log(db, f"report_{decision}", actor_id=user.id, target_type="report", target_id=r.id, note=note)
    if decision == "founded":
        target = db.get(User, r.target_id)
        scoring.record(db, target, f"Signalement fondé #{r.id}")
        if target.role == "point":
            pt = db.scalar(select(CollectionPoint).where(CollectionPoint.owner_user_id == target.id))
            if pt:
                scoring.record_point(db, pt, f"Pénalité: signalement fondé #{r.id}")
    db.commit()
    flash(request, "Fondé: -%d points + impact score fiabilité." % REPORT_PENALTY if decision == "founded"
          else "Non fondé: aucun impact.")
    return _back("/admin/reports")


# ------------------------------------------------------------------ users

@router.get("/users")
def users(request: Request, q: str = "", role: str = "", user: User = Depends(guard), db: Session = Depends(get_db)):
    stmt = select(User)
    if role:
        stmt = stmt.where(User.role == role)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), User.phone.like(like), User.email.ilike(like)))
    rows = db.scalars(stmt.order_by(User.created_at.desc()).limit(200)).all()
    return render(request, "admin/users.html", user=user, nav="users", rows=rows, q=q, role=role)


@router.post("/users/{uid}/{action}", dependencies=[Depends(verify_csrf)])
def user_action(uid: int, action: str, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u or u.id == user.id or action not in ("block", "unblock", "unlock"):
        raise HTTPException(404)
    if action == "block":
        u.status = "blocked"
    elif action == "unblock":
        u.status = "active"
    u.failed_pin, u.locked_until = (0, None) if action != "block" else (u.failed_pin, u.locked_until)
    audit.log(db, f"user_{action}", actor_id=user.id, target_type="user", target_id=u.id)
    db.commit()
    flash(request, f"{u.full_name}: {action}.")
    return _back(request.headers.get("referer") or "/admin/users")


# ------------------------------------------------------------------ governorates

@router.get("/governorates")
def governorates(request: Request, month: str = "", user: User = Depends(guard), db: Session = Depends(get_db)):
    month = month or datetime.now().strftime("%Y-%m")
    return render(request, "admin/governorates.html", user=user, nav="gov", ranking=insights.governorate_ranking(db, month),
                  month=month)


# ------------------------------------------------------------------ campaigns

@router.get("/campaigns")
def campaigns(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    rows = db.scalars(select(Campaign).order_by(Campaign.start.desc())).all()
    return render(request, "admin/campaigns.html", user=user, nav="campaigns", rows=rows, governorates=GOVERNORATES,
                  today=date.today())


@router.post("/campaigns", dependencies=[Depends(verify_csrf)])
async def campaign_create(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    f = await request.form()
    try:
        c = Campaign(sponsor_name=f["sponsor_name"].strip(), title=f["title"].strip(),
                     governorate=f.get("governorate") or None, bonus_points=int(f["bonus_points"]),
                     start=date.fromisoformat(f["start"]), end=date.fromisoformat(f["end"]))
        if not c.sponsor_name or not c.title or c.end < c.start or not 0 < c.bonus_points <= 1000:
            raise ValueError
    except (KeyError, ValueError):
        flash(request, "Ma3loumet el campagne mouch s7a7.", "err")
        return _back("/admin/campaigns")
    db.add(c)
    db.flush()
    audit.log(db, "campaign_created", actor_id=user.id, target_type="campaign", target_id=c.id)
    db.commit()
    flash(request, f"Campagne « {c.title} » t3amlet.")
    return _back("/admin/campaigns")


# ------------------------------------------------------------------ audit

@router.get("/audit")
def audit_page(request: Request, action: str = "", user: User = Depends(guard), db: Session = Depends(get_db)):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(200)).all()
    actors = {u.id: u for u in db.scalars(select(User).where(User.id.in_({r.actor_id for r in rows if r.actor_id})))}
    actions = db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)).all()
    return render(request, "admin/audit.html", user=user, nav="audit", rows=rows, actors=actors, actions=actions,
                  action=action)
