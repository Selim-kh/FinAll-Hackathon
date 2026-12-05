"""Collector <-> point ratings. One prompt at a time, only for a recent confirmed sale, at most every few days:
people rate "from time to time", not after every bag."""
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CollectionPoint, Rating, Sale, SaleParticipant, User

WINDOW_DAYS = 14   # only sales confirmed in the last 2 weeks are worth rating
COOLDOWN_DAYS = 3  # after rating (or skipping), no new prompt for 3 days
TAGS = {
    "collector": ["Khlas fel wa9t", "Wazn s7i7", "Mo3amla behya", "Ta2khir fel khlas", "Wazn ghalet"],
    "point": ["Matière ndhifa", "Mfarza behi", "Wazn kif ma 9al", "Matière mkhallta", "Wazn mzayed"],
}


class RatingError(Exception):
    pass


def _target(db: Session, rater: User, sale: Sale) -> int | None:
    if rater.role == "collector":
        if any(p.collector_id == rater.id for p in sale.participants):
            return db.scalar(select(CollectionPoint.owner_user_id).where(CollectionPoint.id == sale.point_id))
        return None
    owner = db.scalar(select(CollectionPoint.owner_user_id).where(CollectionPoint.id == sale.point_id))
    if owner == rater.id and sale.participants:
        return sale.participants[0].collector_id
    return None


def pending(db: Session, user: User, now: datetime | None = None) -> dict | None:
    """The one sale this user is invited to rate now, or None."""
    now = now or datetime.now()
    last = db.scalar(select(func.max(Rating.created_at)).where(Rating.rater_id == user.id))
    if last and last > now - timedelta(days=COOLDOWN_DAYS):
        return None
    rated = select(Rating.sale_id).where(Rating.rater_id == user.id)
    q = select(Sale).where(Sale.status == "confirmed", Sale.confirmed_at >= now - timedelta(days=WINDOW_DAYS),
                           Sale.id.not_in(rated))
    if user.role == "collector":
        q = q.join(SaleParticipant).where(SaleParticipant.collector_id == user.id)
    else:
        q = q.join(CollectionPoint, CollectionPoint.id == Sale.point_id).where(CollectionPoint.owner_user_id == user.id)
    sale = db.scalar(q.order_by(Sale.confirmed_at.desc()).limit(1))
    if not sale:
        return None
    target = db.get(User, _target(db, user, sale))
    if user.role == "collector":
        name = db.scalar(select(CollectionPoint.name).where(CollectionPoint.id == sale.point_id))
    else:
        name = target.full_name if target else "?"
    return {"sale": sale, "name": name, "tags": TAGS[user.role if user.role == "collector" else "point"]}


def rate(db: Session, rater: User, sale_id: int, stars: int, comment: str = "") -> Rating:
    sale = db.get(Sale, sale_id)
    if not sale or sale.status != "confirmed":
        raise RatingError("Bi3a mouch m2akda")
    target = _target(db, rater, sale)
    if not target:
        raise RatingError("Ma tnajjemch t9ayyem el bi3a hedhi")
    if db.scalar(select(Rating.id).where(Rating.sale_id == sale_id, Rating.rater_id == rater.id)):
        raise RatingError("9ayyamt el bi3a hedhi 9bal")
    if not 0 <= stars <= 5:
        raise RatingError("Étoiles bin 1 w 5")
    r = Rating(sale_id=sale_id, rater_id=rater.id, target_id=target, stars=stars,
               comment=(comment or "").strip()[:200] or None)
    db.add(r)
    return r


def summary(db: Session, user_id: int) -> dict:
    """Average stars received (skips excluded) + most frequent tags."""
    rows = db.execute(select(Rating.stars, Rating.comment).where(Rating.target_id == user_id, Rating.stars > 0)).all()
    if not rows:
        return {"avg": None, "n": 0, "tags": []}
    counts: dict[str, int] = {}
    for _, c in rows:
        for t in (c or "").split(" · "):
            if t:
                counts[t] = counts.get(t, 0) + 1
    tags = sorted(counts.items(), key=lambda x: -x[1])[:3]
    return {"avg": round(sum(s for s, _ in rows) / len(rows), 1), "n": len(rows), "tags": tags}


def summaries(db: Session, user_ids) -> dict[int, dict]:
    return {uid: summary(db, uid) for uid in set(user_ids)}
