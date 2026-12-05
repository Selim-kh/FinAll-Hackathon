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
