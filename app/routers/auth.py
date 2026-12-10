import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app import i18n
from app.database import get_db
from app.deps import ROLE_HOME, current_user_optional, verify_csrf
from app.models import User
from app.security import hash_secret, new_otp, valid_pin, verify_secret
from app.services import accounts, audit, sms
from app.services.accounts import GOVERNORATES, AuthError
from app.templating import render

router = APIRouter(prefix="/auth")

LOGIN_ROLES = {"collector": ("collector",), "point": ("point",), "partner": ("partner", "admin")}
REGISTER_ROLES = ("collector", "point")


def _err(request: Request, exc: AuthError) -> str:
    return i18n.t(exc.key, request.session.get("lang", i18n.DEFAULT_LANG), **exc.kw)


def _start_session(request: Request, user: User) -> None:
    request.session.pop("pending", None)
    request.session["user_id"] = user.id
    request.session["role"] = user.role


def _hx_redirect(url: str) -> Response:
    return Response(status_code=204, headers={"HX-Redirect": url})


# ---------- sign in ----------

@router.get("/login")
def login_page(request: Request, role: str | None = None, user: User | None = Depends(current_user_optional)):
    if user:
        return RedirectResponse(ROLE_HOME[user.role], status_code=303)
    return render(request, "auth/login.html", role=role if role in LOGIN_ROLES else None)


@router.get("/login/form")
def login_form(request: Request, role: str = "collector"):
    role = role if role in LOGIN_ROLES else "collector"
    return render(request, "auth/_login_form.html", role=role)


@router.post("/login", dependencies=[Depends(verify_csrf)])
async def login_submit(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    role = form.get("role", "collector")
    role = role if role in LOGIN_ROLES else "collector"
    ip = request.client.host if request.client else None
    try:
        if role == "partner":
            user = accounts.login_with_password(db, form.get("email", ""), form.get("password", ""),
                                                LOGIN_ROLES[role])
        else:
            user = accounts.login_with_pin(db, form.get("identifier", ""), form.get("pin", ""), LOGIN_ROLES[role])
    except AuthError as exc:
        audit.log(db, "login_failed", ip=ip, role=role)
        db.commit()
        return render(request, "auth/_login_form.html", role=role, error=_err(request, exc),
                      identifier=form.get("identifier", ""), email=form.get("email", ""))
    audit.log(db, "login", actor_id=user.id, ip=ip)
    db.commit()
    _start_session(request, user)
    return _hx_redirect(ROLE_HOME[user.role])


@router.post("/logout", dependencies=[Depends(verify_csrf)])
def logout(request: Request):
    lang = request.session.get("lang")
    request.session.clear()
    if lang:
        request.session["lang"] = lang
    return RedirectResponse("/", status_code=303)


# ---------- sign up: form -> OTP (simulated) -> PIN ----------

@router.get("/register")
def register_page(request: Request, role: str | None = None, ref: str | None = None,
                  user: User | None = Depends(current_user_optional)):
    if user:
        return RedirectResponse(ROLE_HOME[user.role], status_code=303)
    return render(request, "auth/register.html", role=role if role in REGISTER_ROLES else None,
                  ref=(ref or "").upper()[:16], governorates=GOVERNORATES)


@router.get("/register/form")
def register_form(request: Request, role: str = "collector", ref: str = ""):
    role = role if role in REGISTER_ROLES else "collector"
    return render(request, "auth/_register_form.html", role=role, governorates=GOVERNORATES,
                  data={"referral_code": ref.upper()[:16]})


@router.post("/register", dependencies=[Depends(verify_csrf)])
async def register_submit(request: Request, db: Session = Depends(get_db)):
    form = dict(await request.form())
    role = form.get("role") if form.get("role") in REGISTER_ROLES else "collector"
    try:
        pending = (accounts.validate_collector_signup(db, form) if role == "collector"
                   else accounts.validate_point_signup(db, form))
    except AuthError as exc:
        return render(request, "auth/_register_form.html", role=role, governorates=GOVERNORATES,
                      data=form, error=_err(request, exc))
    pending["sends"] = 0
    return _send_code(request, pending)


def _send_code(request: Request, pending: dict, error: str | None = None):
    """New 6-digit code, sent in the background (demo: shown on screen)."""
    otp = new_otp()
    # keep every code sent for this sign-up (max 3 sends): an SMS that arrives late after « Ab3ath marra okhra »
    # must still work, the user cannot know which one is the newest
    pending["otp_hashes"] = (pending.get("otp_hashes") or [])[-2:] + [hash_secret(otp)]
    pending["step"] = "otp"
    pending["sends"] = pending.get("sends", 0) + 1
    pending["sent_at"] = time.time()
    request.session["pending"] = pending
    sms.send_otp(pending["phone"], otp)
    return _otp_screen(request, pending, error)


def _otp_screen(request: Request, pending: dict, error: str | None = None):
    st = sms.status(pending["phone"])
    show = st.get("code") if st.get("state") in ("demo", "failed") else None
    wait = max(0, int(sms.RESEND_AFTER_SECONDS - (time.time() - pending.get("sent_at", 0))))
    return render(request, "auth/_otp.html", phone=pending["phone"], demo_otp=show, sms_state=st.get("state"),
                  error=error, resend_wait=wait, can_resend=pending.get("sends", 0) < sms.MAX_SENDS_PER_SIGNUP)


@router.get("/otp/status")
def otp_status(request: Request):
    """Polled by the OTP screen while the SMS is being sent."""
    pending = request.session.get("pending")
    if not pending or pending.get("step") != "otp":
        return HTMLResponse("")
    st = sms.status(pending["phone"])
    return render(request, "auth/_otp_status.html", state=st.get("state"), reason=st.get("error"),
                  code=st.get("code") if st.get("state") in ("demo", "failed") else None)


@router.post("/otp/resend", dependencies=[Depends(verify_csrf)])
def otp_resend(request: Request):
    pending = request.session.get("pending")
    if not pending or pending.get("step") != "otp":
        return render(request, "auth/_register_form.html", role="collector", governorates=GOVERNORATES,
                      data={}, error=_err(request, AuthError("err_session")))
    if pending.get("sends", 0) >= sms.MAX_SENDS_PER_SIGNUP:
        return _otp_screen(request, pending, "Wsolt lel 7add: 3awed el inscription ba3d chwaya.")
    if time.time() - pending.get("sent_at", 0) < sms.RESEND_AFTER_SECONDS:
        return _otp_screen(request, pending)
    return _send_code(request, pending)


@router.post("/otp/verify", dependencies=[Depends(verify_csrf)])
async def otp_verify(request: Request):
    form = await request.form()
    pending = request.session.get("pending")
    if not pending or pending.get("step") != "otp":
        return render(request, "auth/_register_form.html", role="collector", governorates=GOVERNORATES,
                      data={}, error=_err(request, AuthError("err_session")))
    code = "".join(ch for ch in form.get("otp", "") if ch.isdigit())
    if len(code) != 6 or not any(verify_secret(code, h) for h in pending.get("otp_hashes") or []):
        return _otp_screen(request, pending, _err(request, AuthError("err_otp")))
    pending["step"] = "pin"
    pending.pop("otp_hashes", None)
    request.session["pending"] = pending
    return render(request, "auth/_pin_setup.html")


@router.post("/register/pin", dependencies=[Depends(verify_csrf)])
async def register_pin(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    pending = request.session.get("pending")
    if not pending or pending.get("step") != "pin":
        return render(request, "auth/_register_form.html", role="collector", governorates=GOVERNORATES,
                      data={}, error=_err(request, AuthError("err_session")))
    pin, pin2 = form.get("pin", ""), form.get("pin_confirm", "")
    if not valid_pin(pin):
        return render(request, "auth/_pin_setup.html", error=_err(request, AuthError("err_pin_format")))
    if pin != pin2:
        return render(request, "auth/_pin_setup.html", error=_err(request, AuthError("err_pin_mismatch")))
    try:
        user = accounts.create_account(db, pending, pin)
        db.flush()
        audit.log(db, "register", actor_id=user.id, target_type="user", target_id=user.id,
                  ip=request.client.host if request.client else None, role=user.role)
        db.commit()
    except Exception:
        db.rollback()
        raise
    _start_session(request, user)
    request.session["flash"] = "welcome_new"
    return _hx_redirect(ROLE_HOME[user.role])
