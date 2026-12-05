"""SMS sending for the sign-up code.

SMS_MODE (in .env):
  demo       -> nothing is sent, the code is shown on screen (default, instant, free)
  phonelink  -> Windows Phone Link sends a real SMS through the paired phone (hackathon demo only:
                it drives the Phone Link window, so it needs this PC, Phone Link open and the phone connected)

Sending runs in a background thread so the page never waits. The status is kept in memory per phone
so the OTP screen can poll it; if sending fails the screen falls back to showing the code.
"""
import logging
import threading
import time

from app.config import settings

log = logging.getLogger("raskl.sms")

_status: dict[str, dict] = {}  # phone -> {"state": sending|sent|failed, "code": str, "error": str, "at": float}
_lock = threading.Lock()  # Phone Link can only type one message at a time

RESEND_AFTER_SECONDS = 30
MAX_SENDS_PER_SIGNUP = 3


def otp_text(code: str) -> str:
    return f"Raskl: code mte3ek {code}. Ma t3atih l 7ad."


def mode() -> str:
    import sys
    if "pytest" in sys.modules:  # safety net: the test suite never sends real SMS
        return "demo"
    return (settings.sms_mode or "demo").lower()


def status(phone: str) -> dict:
    return _status.get(phone, {"state": "unknown"})


def send_otp(phone: str, code: str) -> None:
    """Queue the SMS and return immediately."""
    _status[phone] = {"state": "sending", "code": code, "error": "", "at": time.time()}
    if mode() == "demo":
        _status[phone]["state"] = "demo"
        print(f"[Raskl OTP démo] {phone} -> {code}")
        return
    threading.Thread(target=_worker, args=(phone, code), daemon=True).start()


def _worker(phone: str, code: str) -> None:
    try:
        with _lock:
            if mode() == "phonelink":
                from app.services.phonelink import send_sms
                send_sms("+216" + phone, otp_text(code))
            else:
                raise RuntimeError(f"SMS_MODE inconnu: {mode()}")
        _status[phone].update(state="sent")
        log.info("OTP SMS sent to %s via %s", phone[-3:].rjust(8, "*"), mode())
    except Exception as exc:  # never block the sign-up: the screen shows the code instead
        _status[phone].update(state="failed", error=f"{type(exc).__name__}: {exc}"[:200])
        print(f"[Raskl SMS] échec ({exc}); code affiché à l'écran pour {phone}: {code}")
