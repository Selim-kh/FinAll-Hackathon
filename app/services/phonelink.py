"""Send an SMS by driving Windows Phone Link (hackathon demo only, Windows + paired phone).

Phone Link has no public API, so this automates its window with UI Automation (pywinauto):
Messages tab -> New message -> recipient -> text -> Send.

Check that everything is ready WITHOUT sending anything:
    python -m app.services.phonelink --check
Print the controls Phone Link shows right now (to adapt the selectors after an app update):
    python -m app.services.phonelink --dump
"""
import sys
import time

APP_ID = r"shell:appsFolder\Microsoft.YourPhone_8wekyb3d8bbwe!App"
WINDOW_TITLE = "Phone Link"


class PhoneLinkError(RuntimeError):
    pass


def _desktop():
    import comtypes
    try:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)  # needed in background threads
    except OSError:
        pass
    from pywinauto import Desktop
    return Desktop(backend="uia")


def _window(start: bool = True):
    import subprocess
    win = _desktop().window(title=WINDOW_TITLE)
    if not win.exists(timeout=1):
        if not start:
            raise PhoneLinkError("Phone Link mouch m7loul.")
        subprocess.Popen(["explorer.exe", APP_ID])
        if not win.exists(timeout=20):
            raise PhoneLinkError("Phone Link ma t7allech.")
    win.restore() if win.is_minimized() else None
    return win


def _find(win, *, names=(), ids=(), ctype=None, timeout=6.0):
    """First visible control whose automation id is in ids or whose name contains one of names."""
    end = time.time() + timeout
    names = [n.lower() for n in names]
    while time.time() < end:
        for c in win.descendants(control_type=ctype) if ctype else win.descendants():
            ei = c.element_info
            nm = (ei.name or "").lower()
            if (ei.automation_id in ids or any(n in nm for n in names)) and c.is_visible():
                return c
        time.sleep(0.3)
    raise PhoneLinkError(f"Ma l9itech: {names or ids}")


def _blocking_banner(win) -> str | None:
    for c in win.descendants(control_type="Text"):
        nm = (c.element_info.name or "")
        if "Grant permission" in nm or "issues connecting" in nm or "not connected" in nm.lower():
            return nm
    return None


def _open_messages(win) -> None:
    tab = _find(win, ids=("ChatNodeAutomationId",), ctype="TabItem")
    tab.select()
    time.sleep(0.8)


def check() -> str:
    win = _window()
    _open_messages(win)
    problem = _blocking_banner(win)
    if problem:
        raise PhoneLinkError(problem)
    _find(win, ids=("NewMessageButton",), ctype="Button")
    return "Phone Link prêt: Messages accessible, bouton « New message » trouvé."


def send_sms(number: str, text: str) -> None:
    from pywinauto.keyboard import send_keys

    win = _window()
    win.set_focus()
    _open_messages(win)
    problem = _blocking_banner(win)
    if problem:
        raise PhoneLinkError(problem)

    _find(win, ids=("NewMessageButton",), ctype="Button").click_input()
    time.sleep(1.0)
    to = _to_box(win)
    to.click_input()
    send_keys(number.replace("+", "{+}"), with_spaces=True, pause=0.02)
    time.sleep(1.5)
    send_keys("{ENTER}")  # turn the typed number into the recipient chip
    time.sleep(1.0)

    box = _find(win, ids=("InputTextBox",), ctype="Edit")
    box.click_input()
    send_keys(text.replace("{", "{{}").replace("}", "{}}").replace("+", "{+}"), with_spaces=True, pause=0.01)
    time.sleep(0.4)
    _find(win, ids=("SendMessageButton",), ctype="Button", timeout=3).click_input()
    time.sleep(1.5)


def _to_box(win):
    """The recipient field: an Edit named 'To' (the contacts search box shares the same automation id)."""
    end = time.time() + 6
    while time.time() < end:
        for c in win.descendants(control_type="Edit"):
            if (c.element_info.name or "").strip().lower() in ("to", "à") and c.is_visible():
                return c
        time.sleep(0.3)
    raise PhoneLinkError("Champ « To » introuvable dans Phone Link.")


def dump() -> None:
    win = _window()
    for c in win.descendants():
        ei = c.element_info
        if ei.control_type in ("Button", "Edit", "TabItem", "Text", "ListItem") and (ei.name or ei.automation_id):
            print(f"{ei.control_type:9} | {(ei.name or '')[:70]!r} | {ei.automation_id}")


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "--check"
    if arg == "--dump":
        dump()
    elif arg == "--check":
        try:
            print("OK -", check())
        except PhoneLinkError as e:
            print("PAS PRÊT -", e)
            sys.exit(1)
    elif arg == "--send" and len(sys.argv) == 4:
        send_sms(sys.argv[2], sys.argv[3])
        print("Envoyé.")
    else:
        print(__doc__)
