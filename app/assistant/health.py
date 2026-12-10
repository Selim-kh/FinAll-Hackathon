"""Health of the assistant stack: database + each LLM engine. Never returns a secret.

status per component: "ok" | "degraded" (reachable but not usable as configured) | "down" | "not_configured"
"""
import asyncio
import time

import httpx
from sqlalchemy import text

from app.assistant.config import get_config, get_secrets
from app.database import engine as db_engine


def _elapsed(t0: float) -> int:
    return round((time.perf_counter() - t0) * 1000)


async def check_database() -> dict:
    t0 = time.perf_counter()
    try:
        def ping():
            with db_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        await asyncio.to_thread(ping)
        return {"status": "ok", "backend": db_engine.dialect.name, "latency_ms": _elapsed(t0)}
    except Exception as exc:  # noqa: BLE001 - reported, not raised
        return {"status": "down", "backend": db_engine.dialect.name, "error": type(exc).__name__}


async def check_online(client: httpx.AsyncClient) -> dict:
    cfg = get_config().engines.online
    key = get_secrets().gemini_api_key
    base = {"provider": cfg.provider, "model": cfg.model}
    if not key or not key.get_secret_value():
        return {**base, "status": "not_configured", "detail": "GEMINI_API_KEY absente de .env"}
    t0 = time.perf_counter()
    try:  # model metadata: free, consumes no generation quota
        r = await client.get(f"{cfg.base_url}/models/{cfg.model}",
                             headers={"x-goog-api-key": key.get_secret_value()})
    except httpx.HTTPError as exc:
        return {**base, "status": "down", "error": type(exc).__name__}
    if r.status_code == 200:
        return {**base, "status": "ok", "latency_ms": _elapsed(t0)}
    detail = {400: "clé invalide", 401: "clé invalide", 403: "clé refusée", 404: "modèle introuvable",
              429: "quota dépassé"}.get(r.status_code, f"HTTP {r.status_code}")
    return {**base, "status": "degraded" if r.status_code in (404, 429) else "down", "detail": detail}


async def check_local(client: httpx.AsyncClient) -> dict:
    cfg = get_config().engines.local
    base = {"provider": cfg.provider, "model": cfg.model}
    t0 = time.perf_counter()
    try:
        r = await client.get(f"{cfg.base_url}/api/tags")
        r.raise_for_status()
    except httpx.HTTPError as exc:
        return {**base, "status": "down", "error": type(exc).__name__, "detail": "Ollama ne répond pas"}
    names = {m.get("name") for m in r.json().get("models", [])}
    wanted = cfg.model if ":" in cfg.model else f"{cfg.model}:latest"
    if wanted not in names:
        return {**base, "status": "degraded", "detail": f"modèle absent : ollama pull {cfg.model}"}
    return {**base, "status": "ok", "latency_ms": _elapsed(t0)}


async def health() -> dict:
    timeout = get_config().health.timeout_s
    async with httpx.AsyncClient(timeout=timeout) as client:
        db, online, local = await asyncio.gather(check_database(), check_online(client), check_local(client))
    engines = {"online": online, "local": local}
    usable = [k for k, v in engines.items() if v["status"] == "ok"]
    if db["status"] != "ok":
        status = "down"
    elif len(usable) == len(engines):
        status = "ok"
    else:
        status = "degraded"  # the fallback chain still answers if at least one engine is ok
    return {"status": status, "agent": get_config().agent.name, "database": db, "engines": engines,
            "fallback_chain": get_config().engines.fallback_chain, "usable_engines": usable}
