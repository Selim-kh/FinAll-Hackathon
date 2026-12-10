from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app import i18n
from app.config import settings
from app.icons import icon
from app.security import new_csrf_token

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.globals["demo_mode"] = settings.demo_mode
templates.env.globals["icon"] = icon
from app.services.accounts import GOALS, HEARD_FROM, PROFILES  # noqa: E402
templates.env.globals.update(HEARD_FROM=HEARD_FROM, PROFILES=PROFILES, GOALS=GOALS)


def _open_alerts() -> int:
    """Badge on the admin sidebar: TrustAI alerts waiting for a human."""
    from sqlalchemy import func, select

    from app.database import SessionLocal
    from app.models import FraudAlert
    with SessionLocal() as db:
        return db.scalar(select(func.count(FraudAlert.id)).where(FraudAlert.status.in_(("open", "contested")))) or 0


templates.env.globals["open_alerts"] = _open_alerts


def _point_inbox(owner_id: int) -> int:
    """Badge on the point sidebar: sales declared by collectors, waiting for the agent."""
    from sqlalchemy import func, select

    from app.database import SessionLocal
    from app.models import CollectionPoint, Sale
    with SessionLocal() as db:
        return db.scalar(select(func.count(Sale.id)).join(CollectionPoint, CollectionPoint.id == Sale.point_id)
                         .where(CollectionPoint.owner_user_id == owner_id, Sale.status == "declared")) or 0


templates.env.globals["point_inbox"] = _point_inbox


def _market_prices() -> dict[str, int]:
    """Average price per kg paid by the verified points today (millimes), per material code."""
    from sqlalchemy import func, select

    from app.database import SessionLocal
    from app.models import CollectionPoint, Material, PointPrice
    with SessionLocal() as db:
        return {code: round(avg) for code, avg in db.execute(
            select(Material.code, func.avg(PointPrice.price_millimes_per_kg)).join(PointPrice)
            .join(CollectionPoint, CollectionPoint.id == PointPrice.point_id)
            .where(CollectionPoint.verified.is_(True)).group_by(Material.code))}


templates.env.globals["market_prices"] = _market_prices
templates.env.filters["dt"] = lambda m: f"{(m or 0) / 1000:,.2f}".replace(",", " ")
templates.env.filters["kg"] = lambda g: f"{(g or 0) / 1000:,.1f}".replace(",", " ").replace(".0", "")


def flash(request: Request, msg: str, kind: str = "ok") -> None:
    """Message shown once on the next page. kind: ok | err | info"""
    request.session["flash"] = {"msg": msg, "kind": kind}


def _ctx(request: Request) -> dict:
    session = request.session
    if "csrf" not in session:
        session["csrf"] = new_csrf_token()
    lang = session.get("lang", i18n.DEFAULT_LANG)
    fl = session.pop("flash", None)
    if isinstance(fl, str):  # locale key
        fl = {"msg": i18n.t(fl, lang), "kind": "ok"}
    return {
        "flash": fl,
        "lang": lang,
        "dir": "rtl" if lang == "ar" else "ltr",
        "csrf_token": session["csrf"],
        "t": lambda key, **kw: i18n.t(key, lang, **kw),
    }


def render(request: Request, name: str, status_code: int = 200, headers: dict | None = None, **context):
    return templates.TemplateResponse(request, name, {**_ctx(request), **{k: v for k, v in context.items() if k != "flash"}},
                                      status_code=status_code, headers=headers)


def _now():
    from datetime import datetime
    return datetime.now()


templates.env.globals["now"] = _now


def _debt_now(sale):
    """What a point owes on a sale right now: rest, waiting bonus, deadline (see sales.debt_now)."""
    from app.services.sales import debt_now
    return debt_now(sale)


templates.env.globals["debt_now"] = _debt_now


def money_done(request: Request, title: str, before: int, after: int, lines: list[tuple[str, int]],
               receipt: str | None = None) -> None:
    """Remember a money operation: the next page shows the popup with the balance going down/up."""
    request.session["money_done"] = {"title": title, "before": before, "after": after, "lines": lines,
                                     "receipt": receipt}


def _pop_money_done(request: Request):
    return request.session.pop("money_done", None)


templates.env.globals["pop_money_done"] = _pop_money_done


def _asset_v(rel: str) -> str:
    """Cache-busting: the URL changes each time the file changes, so browsers never keep an old pin.js/app.css."""
    from pathlib import Path
    f = Path(__file__).resolve().parent / "static" / rel
    return str(int(f.stat().st_mtime)) if f.exists() else "0"


templates.env.globals["asset_v"] = _asset_v
