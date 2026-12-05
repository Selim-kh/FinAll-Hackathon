from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import ROLE_HOME, current_user_optional
from app.i18n import LANGS
from app.models import User
from app.services import insights
from app.templating import render

router = APIRouter()

# Demo-only podium until the real monthly ranking is computed (admin step)
DEMO_PODIUM = [
    {"rank": 1, "name": "Sfax", "points": "48 200", "kg": "5 120"},
    {"rank": 2, "name": "Tunis", "points": "45 900", "kg": "4 870"},
    {"rank": 3, "name": "Sousse", "points": "39 400", "kg": "4 010"},
]


@router.get("/")
def home(request: Request, user: User | None = Depends(current_user_optional)):
    return render(request, "public/home.html", user=user, podium=DEMO_PODIUM,
                  home_url=ROLE_HOME.get(user.role) if user else None)


@router.get("/services")
def services(request: Request, user: User | None = Depends(current_user_optional)):
    return render(request, "public/services.html", user=user)


@router.get("/tartib")
def ranking(request: Request, user: User | None = Depends(current_user_optional), db: Session = Depends(get_db)):
    live = insights.governorate_ranking(db)
    return render(request, "public/tartib.html", user=user, podium=live[:3] if len(live) >= 3 else DEMO_PODIUM,
                  live=len(live) >= 3)


@router.get("/lang/{lang}")
def set_lang(lang: str, request: Request):
    if lang in LANGS:
        request.session["lang"] = lang
    # stay on the same site: keep only the path of the referer
    ref = urlparse(request.headers.get("referer") or "/")
    return RedirectResponse((ref.path or "/") + (f"?{ref.query}" if ref.query else ""), status_code=303)
