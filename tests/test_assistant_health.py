"""Étape 1 : configuration YAML + secrets (SecretStr) + /health (base et moteurs, sans réseau réel)."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.assistant import config, health
from app.main import app


def run(coro):
    return asyncio.run(coro)


def mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.fixture()
def with_key(monkeypatch):
    monkeypatch.setattr(health, "get_secrets", lambda: config.Secrets(gemini_api_key=SecretStr("test-key-123")))


def test_yaml_config_loads():
    cfg = config.load_config()
    assert cfg.agent.name == "mosa3dik thaki"
    assert cfg.agent.max_tool_rounds == 6 and cfg.agent.memory_messages == 20
    assert cfg.engines.fallback_chain == ["online", "local"]
    assert cfg.engines.local.provider == "ollama" and cfg.engines.online.provider == "gemini"
    assert {"phone_tn", "email"} <= set(cfg.confidentiality.patterns)


def test_secret_never_printed():
    s = config.Secrets(gemini_api_key=SecretStr("AQ.super-secret"))
    assert "super-secret" not in repr(s) and "super-secret" not in str(s.model_dump())


def test_online_ok_and_errors(with_key):
    seen = {}

    def ok(req):
        seen["key"] = req.headers.get("x-goog-api-key")
        return httpx.Response(200, json={"name": "models/x"})

    assert run(health.check_online(mock_client(ok)))["status"] == "ok"
    assert seen["key"] == "test-key-123"  # sent in a header, never in the URL
    bad = run(health.check_online(mock_client(lambda r: httpx.Response(403))))
    assert bad["status"] == "down" and bad["detail"] == "clé refusée"
    quota = run(health.check_online(mock_client(lambda r: httpx.Response(429))))
    assert quota["status"] == "degraded"


def test_online_not_configured(monkeypatch):
    monkeypatch.setattr(health, "get_secrets", lambda: config.Secrets(gemini_api_key=None))
    assert run(health.check_online(mock_client(lambda r: httpx.Response(200))))["status"] == "not_configured"


def test_local_states():
    tags = {"models": [{"name": "qwen3:4b"}, {"name": "bge-m3:latest"}]}
    assert run(health.check_local(mock_client(lambda r: httpx.Response(200, json=tags))))["status"] == "ok"
    missing = run(health.check_local(mock_client(lambda r: httpx.Response(200, json={"models": []}))))
    assert missing["status"] == "degraded" and "ollama pull" in missing["detail"]

    def refused(req):
        raise httpx.ConnectError("refused")

    assert run(health.check_local(mock_client(refused)))["status"] == "down"


def test_health_endpoint_degraded_but_200(monkeypatch):
    async def online(_c):
        return {"status": "down"}

    async def local(_c):
        return {"status": "ok"}

    monkeypatch.setattr(health, "check_online", online)
    monkeypatch.setattr(health, "check_local", local)
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "degraded" and body["database"]["status"] == "ok"
    assert body["usable_engines"] == ["local"]


def test_health_endpoint_down_when_db_down(monkeypatch):
    async def db_down():
        return {"status": "down"}

    async def ok(_c):
        return {"status": "ok"}

    monkeypatch.setattr(health, "check_database", db_down)
    monkeypatch.setattr(health, "check_online", ok)
    monkeypatch.setattr(health, "check_local", ok)
    assert TestClient(app).get("/health").status_code == 503
