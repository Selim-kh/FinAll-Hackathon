"""Assistant agent: tools on real data, memory, PIN-gated actions, LLM loop (with a fake Claude), rules fallback."""
import os
import re
import tempfile
from types import SimpleNamespace as NS

os.environ["SMS_MODE"] = "demo"  # tests must NEVER send real SMS
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(tempfile.mkdtemp(), 'assistant.db')}")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AssistantMessage, User, Wallet  # noqa: E402
from app.services import agent, agent_tools  # noqa: E402
from scripts import seed  # noqa: E402

HX = {"HX-Request": "true"}


@pytest.fixture()
def client(monkeypatch):
    seed.main()
    monkeypatch.setattr(agent, "provider", lambda: "rules")
    with TestClient(app) as c:
        yield c


def _token(c, url="/auth/login"):
    return re.search(r'"X-CSRF-Token": "([^"]+)"', c.get(url).text).group(1)


def _login(c):
    r = c.post("/auth/login", data={"role": "collector", "identifier": "B-10452", "pin": "1234"},
               headers={**HX, "X-CSRF-Token": _token(c)})
    assert r.headers.get("HX-Redirect")


def _post(c, url, data):
    tok = _token(c, "/c/voice")
    return c.post(url, data={**data, "csrf_token": tok}, headers={"X-CSRF-Token": tok}).json()


def _ahmed(db):
    from app.services.accounts import find_by_identifier
    return find_by_identifier(db, "B-10452")


def _balance(db, u):
    return db.scalar(select(Wallet).where(Wallet.user_id == u.id)).balance_millimes


def test_tools_read_real_data(client):
    with SessionLocal() as db:
        u = _ahmed(db)
        ov = agent_tools.get_wallet_overview(db, u)
        assert ov["balance_dt"] == round(_balance(db, u) / 1000, 3)
        assert agent_tools.get_income(db, u, "month")["confirmed_sales"] >= 0
        assert agent_tools.get_credit_readiness(db, u)["current_tier"] >= 1
        assert agent_tools.simulate_savings(db, u, target_dt=400, monthly_dt=50)["months"] == 8
        assert "due" in agent_tools.get_bills(db, u)


def test_prepare_topup_and_confirm_with_pin(client):
    _login(client)
    with SessionLocal() as db:
        u = _ahmed(db)
        before = _balance(db, u)
        res = agent_tools.prepare_action(db, u, kind="topup", operator="ooredoo", amount_dt=5, phone="22000001")
        db.commit()
    assert "Ooredoo" in res["summary"] and res["balance_after_dt"] == round((before - 5000) / 1000, 3)
    bad = _post(client, "/c/assistant/confirm", {"action_id": res["action_id"], "pin": "0000"})
    assert bad["ok"] is False
    ok = _post(client, "/c/assistant/confirm", {"action_id": res["action_id"], "pin": "1234"})
    assert ok["ok"], ok
    with SessionLocal() as db:
        assert _balance(db, _ahmed(db)) == before - 5000
    again = _post(client, "/c/assistant/confirm", {"action_id": res["action_id"], "pin": "1234"})
    assert again["ok"] is False  # an action runs once


def test_project_rules_withdraw_at_point_and_transfer_fee(client):
    with SessionLocal() as db:
        u = _ahmed(db)
        # this project: cash withdrawal only at a collection point, never from the app
        with pytest.raises(agent_tools.ActionError, match="point de collecte"):
            agent_tools.prepare_action(db, u, kind="withdraw", amount_dt=5)
        with pytest.raises(agent_tools.ActionError, match="introuvable"):
            agent_tools.prepare_action(db, u, kind="transfer", amount_dt=5, recipient="99999999")
        other = db.scalar(select(User).where(User.role == "collector", User.status == "active", User.id != u.id,
                                             User.phone.is_not(None)))
        res = agent_tools.prepare_action(db, u, kind="transfer", amount_dt=5, recipient=other.phone)
        assert "frais 0.100 DT" in res["summary"]  # 1 %, minimum 0.100 DT, shown before the PIN
        assert res["balance_after_dt"] == round((_balance(db, u) - 5100) / 1000, 3)
        with pytest.raises(agent_tools.ActionError, match="insuffisant"):
            agent_tools.prepare_action(db, u, kind="topup", operator="Orange", amount_dt=9999, phone="22000001")


def test_rules_fallback_and_memory(client):
    _login(client)
    with SessionLocal() as db:
        bal = f"{_balance(db, _ahmed(db)) / 1000:.2f} DT"
    d = _post(client, "/c/assistant/chat", {"text": "9addech 3andi fel compte"})
    assert d["mode"] == "rules" and bal in d["reply"]
    assert client.get("/c/voice").status_code == 200
    with SessionLocal() as db:
        roles = [m.role for m in db.scalars(select(AssistantMessage).order_by(AssistantMessage.id))]
    assert roles == ["user", "assistant"]


def test_llm_error_falls_back_to_rules(client, monkeypatch):
    def boom(body):
        raise RuntimeError("network down")

    monkeypatch.setattr(agent, "provider", lambda: "gemini")
    monkeypatch.setattr(agent, "_gemini_post", boom)
    _login(client)
    d = _post(client, "/c/assistant/chat", {"text": "9addech 3andi fel compte"})
    assert d["mode"] == "rules" and "DT" in d["reply"]


def test_gemini_loop_function_calls_and_memory(client, monkeypatch):
    """Fake Gemini REST: two function calls in one turn (two top-ups), then a text answer."""
    bodies = []

    def fake_post(body):
        bodies.append(body)
        rounds = sum(1 for c in body["contents"] if any("functionResponse" in p for p in c["parts"]))
        if rounds == 0:
            return {"candidates": [{"content": {"role": "model", "parts": [
                {"functionCall": {"name": "prepare_action", "args": {"kind": "topup", "operator": "Ooredoo",
                                                                     "amount_dt": 5, "phone": "22000001"}}, "thoughtSignature": "sig"},
                {"functionCall": {"name": "prepare_action", "args": {"kind": "topup", "operator": "Orange",
                                                                     "amount_dt": 2, "phone": "22000001"}}}]}}]}
        return {"candidates": [{"content": {"role": "model", "parts": [
            {"text": "pensée interne", "thought": True},
            {"text": "Behi, akked el zouz recharges bel code serri."}]}}]}

    monkeypatch.setattr(agent, "provider", lambda: "gemini")
    monkeypatch.setattr(agent, "_gemini_post", fake_post)
    _login(client)
    d = _post(client, "/c/assistant/chat", {"text": "rechargili ooredoo 5 w orange 2"})
    assert d["provider"] == "gemini" and d["reply"] == "Behi, akked el zouz recharges bel code serri."
    assert [a["summary"].split()[1] for a in d["actions"]] == ["Ooredoo", "Orange"]
    second = bodies[-1]["contents"]
    assert second[-2]["parts"][0]["thoughtSignature"] == "sig"  # model turn echoed unchanged
    assert {p["functionResponse"]["name"] for p in second[-1]["parts"]} == {"prepare_action"}
    assert "solde_dt" in bodies[0]["systemInstruction"]["parts"][0]["text"]  # profile injected
    _post(client, "/c/assistant/chat", {"text": "w ba3d?"})
    roles = [c["role"] for c in bodies[-1]["contents"]]
    assert roles[:3] == ["user", "model", "user"]


def test_reply_uses_one_alphabet():
    # an Arabic word slipped into a darija-in-Latin reply is rewritten in Arabizi; an Arabic reply is kept
    assert agent.fix_script("Tnajjem tasta3melhom kif ma tحب.") == "Tnajjem tasta3melhom kif ma t7eb."
    assert agent.fix_script("walla 5دماتna") == "walla 5dmatna"
    assert agent.fix_script("عندك 12 دينار.") == "عندك 12 دينار."
    assert agent.fix_script("3andek 12 DT.") == "3andek 12 DT."
