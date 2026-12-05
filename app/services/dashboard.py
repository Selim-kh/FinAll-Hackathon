"""Data for the collector dashboard (the inspiration image)."""
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (EcoLedger, Material, PointsLedger, SavingsGoal, ScoreSnapshot, User, Wallet,
                        WalletTransaction)

TX_ICON = {
    "sale_credit": "recycle", "bill": "bill", "withdraw": "cash", "transfer_out": "send",
    "transfer_in": "receive", "topup": "receive", "savings_in": "piggy", "savings_out": "piggy",
    "insurance": "shield", "advance_in": "receive", "advance_repay": "send", "points": "gift",
}

SCORE_LABELS = [(85, "Mumtez barcha"), (70, "Mumtez"), (55, "Behi"), (40, "Mta3adel"), (0, "Lezmou ya5dem")]


def money(millimes: int) -> str:
    """152500 -> '152.50'"""
    return f"{millimes / 1000:,.2f}".replace(",", " ")


def when_label(dt: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now()
    d = dt.date()
    if d == now.date():
        day = "Elyoum"
    elif d == now.date() - timedelta(days=1):
        day = "Elbera7"
    else:
        months = ["Jan", "Fév", "Mar", "Avr", "Mai", "Juin", "Juil", "Août", "Sep", "Oct", "Nov", "Déc"]
        day = f"{d.day} {months[d.month - 1]}"
    return f"{day} · {dt:%H:%M}"


def _month_income(db: Session, wallet_id: int, first: date, last: date) -> int:
    return db.scalar(
        select(func.coalesce(func.sum(WalletTransaction.amount_millimes), 0)).where(
            WalletTransaction.wallet_id == wallet_id,
            WalletTransaction.type == "sale_credit",
            WalletTransaction.created_at >= datetime.combine(first, datetime.min.time()),
            WalletTransaction.created_at < datetime.combine(last, datetime.min.time()),
        )
    ) or 0


def collector_dashboard(db: Session, user: User) -> dict:
    now = datetime.now()
    today = now.date()
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
    balance = wallet.balance_millimes if wallet else 0

    # balance trend: income of the last 30 days vs the 30 days before
    trend = None
    if wallet:
        cur = _month_income(db, wallet.id, today - timedelta(days=29), today + timedelta(days=1))
        prev = _month_income(db, wallet.id, today - timedelta(days=59), today - timedelta(days=29))
        if prev:
            trend = round(100 * (cur - prev) / prev, 1)

    # activity feed = wallet ledger + points bonuses (referral, campaign...)
    feed = []
    if wallet:
        for tx in db.scalars(select(WalletTransaction).where(WalletTransaction.wallet_id == wallet.id)
                             .order_by(WalletTransaction.created_at.desc()).limit(6)):
            feed.append({"label": tx.label, "when": tx.created_at, "icon": TX_ICON.get(tx.type, "cash"),
                         "value": f"{'+' if tx.amount_millimes > 0 else '−'}{money(abs(tx.amount_millimes))} DT",
                         "positive": tx.amount_millimes > 0})
    for p in db.scalars(select(PointsLedger).where(PointsLedger.user_id == user.id,
                                                   PointsLedger.reason.in_(("referral", "duo", "group", "campaign")),
                                                   PointsLedger.status == "granted")
                        .order_by(PointsLedger.created_at.desc()).limit(3)):
        label = {"referral": "Bonus parrainage", "duo": "Bonus jam3a m3a sa7bek",
                 "group": "Bonus groupe", "campaign": "Bonus campagne"}[p.reason]
        feed.append({"label": label, "when": p.created_at, "icon": "gift",
                     "value": f"+{p.amount} no9ta", "positive": None})
    feed.sort(key=lambda x: x["when"], reverse=True)
    for item in feed:
        item["when_label"] = when_label(item["when"], now)
    feed = feed[:4]

    # score (latest snapshot)
    snap = db.scalar(select(ScoreSnapshot).where(ScoreSnapshot.user_id == user.id)
                     .order_by(ScoreSnapshot.created_at.desc()))
    score = None
    if snap:
        label = next(lbl for lim, lbl in SCORE_LABELS if snap.total >= lim)
        score = {"total": snap.total, "label": label,
                 "checks": [b for b in snap.breakdown if b.get("ok")][:4] or snap.breakdown[:4]}

    goal = db.scalar(select(SavingsGoal).where(SavingsGoal.user_id == user.id, SavingsGoal.status == "active")
                     .order_by(SavingsGoal.created_at))

    points_total = db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                             .where(PointsLedger.user_id == user.id, PointsLedger.status == "granted")) or 0
    points_today = db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                             .where(PointsLedger.user_id == user.id, PointsLedger.status == "granted",
                                    PointsLedger.created_at >= datetime.combine(today, datetime.min.time()))) or 0

    month = today.strftime("%Y-%m")
    plastic_kg = db.scalar(
        select(func.coalesce(func.sum(EcoLedger.kg), 0)).join(Material, Material.id == EcoLedger.material_id)
        .where(EcoLedger.user_id == user.id, EcoLedger.month == month, Material.code == "plastic")) or 0
    eco_month = db.scalar(select(func.coalesce(func.sum(PointsLedger.amount), 0))
                          .where(PointsLedger.user_id == user.id, PointsLedger.reason == "sale",
                                 PointsLedger.status == "granted",
                                 PointsLedger.created_at >= datetime.combine(today.replace(day=1),
                                                                             datetime.min.time()))) or 0

    notifications = db.scalar(select(func.count(PointsLedger.id))
                              .where(PointsLedger.user_id == user.id,
                                     PointsLedger.created_at >= now - timedelta(days=3))) or 0

    return {
        "balance": money(balance),
        "trend": trend,
        "feed": feed,
        "score": score,
        "goal": goal,
        "goal_saved": money(goal.saved_millimes) if goal else None,
        "goal_target": f"{goal.target_millimes // 1000}" if goal else None,
        "goal_left": f"{(goal.target_millimes - goal.saved_millimes) // 1000}" if goal else None,
        "points_total": points_total,
        "points_today": points_today,
        "plastic_kg": round(plastic_kg),
        "eco_month": eco_month,
        "notifications": notifications,
        "card": user.active_card,
    }
