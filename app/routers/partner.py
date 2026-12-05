"""Partner (microfinance / bank / insurer) space.

A partner ONLY sees collectors who gave an active consent. The score is explainable and the decision
stays human: the partner records it here (study / approve / decline), Raskl never grants credit itself.
"""
from collections import defaultdict
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role, verify_csrf
from app.models import Advance, AuditLog, Consent, Partner, Sale, SaleItem, SaleParticipant, User, Wallet
from app.services import audit, scoring
from app.services.insights import forecast_next_week
from app.templating import flash, render

router = APIRouter(prefix="/partner")
guard = require_role("partner")
DECISIONS = {"study": "En étude", "approve": "Accord de principe", "decline": "Refus motivé"}


def _back(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def _partner(db: Session, user: User) -> Partner:
    p = db.scalar(select(Partner).where(Partner.user_id == user.id))
    if not p:
        raise HTTPException(403, "Compte partenaire mouch mkammel")
    return p


def _consented(db: Session, partner: Partner, collector_id: int) -> Consent | None:
    return db.scalar(select(Consent).where(Consent.partner_id == partner.id, Consent.collector_id == collector_id,
                                           Consent.revoked_at.is_(None)))


def _monthly(db: Session, user_id: int, months: int = 6) -> list[tuple[str, int]]:
    now = datetime.now()
    inc = scoring.collector_income(db, user_id, now - timedelta(days=31 * months))
    agg = defaultdict(int)
    for w, a in inc:
        agg[w.strftime("%Y-%m")] += a
    keys = []
    y, m = now.year, now.month
    for _ in range(months):
        keys.append(f"{y}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return [(k, agg.get(k, 0)) for k in reversed(keys)]


def _decisions(db: Session, user: User) -> dict[int, AuditLog]:
    rows = db.scalars(select(AuditLog).where(AuditLog.action == "partner_decision", AuditLog.actor_id == user.id)
                      .order_by(AuditLog.created_at)).all()
    return {r.target_id: r for r in rows}  # latest wins


def _profile_row(db: Session, u: User) -> dict:
    res = scoring.compute(db, u)
    monthly = _monthly(db, u.id)
    active = [a for _, a in monthly if a]
    return {"user": u, "score": res["total"], "confidence": res["confidence"],
            "conf_label": scoring.confidence_label(res["confidence"]), "tier": res["tier"],
            "months": res["active_months"], "avg": sum(active) // len(active) if active else 0}


# ------------------------------------------------------------------ list of consenting profiles

@router.get("")
def dashboard(request: Request, min_score: int = 0, tier: int = 0, gov: str = "", user: User = Depends(guard),
              db: Session = Depends(get_db)):
    partner = _partner(db, user)
    consents = db.scalars(select(Consent).where(Consent.partner_id == partner.id, Consent.revoked_at.is_(None))).all()
    people = db.scalars(select(User).where(User.id.in_([c.collector_id for c in consents]),
                                           User.status == "active")).all()
    rows = [_profile_row(db, u) for u in people]
    govs = sorted({r["user"].governorate for r in rows if r["user"].governorate})
    rows = [r for r in rows if r["score"] >= min_score and (not tier or r["tier"] >= tier)
            and (not gov or r["user"].governorate == gov)]
    rows.sort(key=lambda r: -r["score"])
    decisions = _decisions(db, user)
    kpi = {"consents": len(consents), "ready": sum(1 for r in rows if r["tier"] >= 3),
           "avg_score": round(sum(r["score"] for r in rows) / len(rows)) if rows else 0,
           "decisions": len(decisions)}
    return render(request, "partner/dashboard.html", user=user, partner=partner, nav="home", rows=rows, kpi=kpi,
                  min_score=min_score, tier=tier, gov=gov, govs=govs, decisions=decisions,
                  labels=DECISIONS, tiers=scoring.TIERS)


# ------------------------------------------------------------------ profile detail

@router.get("/profiles/{uid}")
def profile(uid: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    partner = _partner(db, user)
    consent = _consented(db, partner, uid)
    c = db.get(User, uid)
    if not consent or not c:
        flash(request, "Ma famma 7atta consentement actif men el barbech hedha.", "err")
        return _back("/partner")
    res = scoring.compute(db, c)
    monthly = _monthly(db, uid)
    now = datetime.now()
    sales = db.execute(select(func.count(Sale.id), func.coalesce(func.sum(SaleItem.weight_g), 0))
                       .join(SaleParticipant, SaleParticipant.sale_id == Sale.id)
                       .join(SaleItem, SaleItem.sale_id == Sale.id)
                       .where(SaleParticipant.collector_id == uid, Sale.status == "confirmed",
                              Sale.confirmed_at >= now - timedelta(days=183))).one()
    advances = db.scalars(select(Advance).where(Advance.user_id == uid).order_by(Advance.created_at.desc())).all()
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == uid))
    audit.log(db, "partner_view_profile", actor_id=user.id, target_type="user", target_id=uid)
    db.commit()
    return render(request, "partner/profile.html", user=user, partner=partner, nav="home", c=c, res=res,
                  conf_label=scoring.confidence_label(res["confidence"]), monthly=monthly, consent=consent,
                  n_sales=sales[0], kg=sales[1] / 1000, advances=advances, wallet=wallet,
                  forecast=forecast_next_week(db, uid), tiers=scoring.TIERS,
                  decision=_decisions(db, user).get(uid), labels=DECISIONS)


@router.post("/profiles/{uid}/decision", dependencies=[Depends(verify_csrf)])
async def decision(uid: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    partner = _partner(db, user)
    if not _consented(db, partner, uid):
        raise HTTPException(403)
    f = await request.form()
    dec = f.get("decision")
    if dec not in DECISIONS:
        raise HTTPException(400)
    try:
        amount = round(float(str(f.get("amount") or 0).replace(",", ".")) * 1000)
    except ValueError:
        amount = 0
    note = (f.get("note") or "").strip()[:300]
    if dec == "decline" and not note:
        flash(request, "Refus lezem ykoun motivé (note obligatoire).", "err")
        return _back(f"/partner/profiles/{uid}")
    audit.log(db, "partner_decision", actor_id=user.id, target_type="user", target_id=uid, decision=dec,
              amount=amount, note=note, product=f.get("product") or "microcrédit")
    db.commit()
    flash(request, f"Décision enregistrée: {DECISIONS[dec]}.")
    return _back(f"/partner/profiles/{uid}")


@router.get("/profiles/{uid}/attestation")
def attestation(uid: int, request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    partner = _partner(db, user)
    c = db.get(User, uid)
    if not c or not _consented(db, partner, uid):
        raise HTTPException(403)
    res = scoring.compute(db, c)
    monthly = _monthly(db, uid)
    active = [a for _, a in monthly if a]
    audit.log(db, "attestation_issued", actor_id=user.id, target_type="user", target_id=uid)
    db.commit()
    return render(request, "partner/attestation.html", user=user, partner=partner, c=c, res=res, monthly=monthly,
                  avg=sum(active) // len(active) if active else 0, total=sum(a for _, a in monthly),
                  now=datetime.now(), ref=f"RSK-{uid:05d}-{datetime.now():%y%m%d}")


# ------------------------------------------------------------------ portfolio

@router.get("/portfolio")
def portfolio(request: Request, user: User = Depends(guard), db: Session = Depends(get_db)):
    partner = _partner(db, user)
    advances = db.scalars(select(Advance).where(Advance.partner_id == partner.id)
                          .order_by(Advance.created_at.desc())).all()
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_(
        {a.user_id for a in advances} | set(_decisions(db, user)))))}
    by = defaultdict(int)
    for a in advances:
        by[a.status] += 1
    lent = sum(a.amount_millimes for a in advances)
    outstanding = sum(a.remaining_millimes for a in advances if a.status in ("active", "late"))
    closed = by["repaid"] + by["late"]
    kpi = {"count": len(advances), "lent": lent, "outstanding": outstanding,
           "fees": sum(a.fee_millimes for a in advances),
           "repay_rate": round(100 * by["repaid"] / closed) if closed else None, "by": dict(by)}
    decisions = sorted(_decisions(db, user).values(), key=lambda r: r.created_at, reverse=True)
    return render(request, "partner/portfolio.html", user=user, partner=partner, nav="portfolio", advances=advances,
                  people=people, kpi=kpi, decisions=decisions, labels=DECISIONS)
