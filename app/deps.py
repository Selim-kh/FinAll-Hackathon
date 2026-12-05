import time

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User

ROLE_HOME = {"collector": "/c", "point": "/p", "partner": "/partner", "admin": "/admin"}
BACKOFFICE_IDLE_SECONDS = 15 * 60  # admin / partner sessions expire after 15 min without a request


class LoginRequired(Exception):
    """Raised to redirect anonymous users to the login page."""


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def current_user_optional(request: Request, db: Session = Depends(get_db)) -> User | None:
    uid = request.session.get("user_id")
    if not uid:
        return None
    user = db.get(User, uid)
    if not user or user.status != "active":
        request.session.pop("user_id", None)
        return None
    if user.role in ("admin", "partner"):
        now, seen = time.time(), request.session.get("seen", 0)
        if seen and now - seen > BACKOFFICE_IDLE_SECONDS:
            request.session.clear()
            return None
        request.session["seen"] = now
    return user


def current_user(user: User | None = Depends(current_user_optional)) -> User:
    if user is None:
        raise LoginRequired()
    return user


def require_role(*roles: str):
    def _guard(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Ma 3andekch el 7a9 tedkhol lehna")
        return user

    return _guard


async def verify_csrf(request: Request) -> None:
    """CSRF: token from the session, sent as the X-CSRF-Token header (HTMX) or a hidden field."""
    expected = request.session.get("csrf")
    sent = request.headers.get("X-CSRF-Token")
    if not sent:
        form = await request.form()
        sent = form.get("csrf_token")
    if not expected or sent != expected:
        raise HTTPException(status_code=403, detail="CSRF token invalid")
