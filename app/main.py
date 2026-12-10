from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app import models  # noqa: F401  (register tables)
from app.config import settings
from app.database import Base, engine
from app.deps import LoginRequired, is_htmx
from app.routers import admin, auth, collector, partner, point, public

BASE_DIR = Path(__file__).parent

def _add_missing_columns() -> None:
    """No migration tool: add the columns created after a database was seeded, so existing data is kept."""
    if engine.dialect.name != "sqlite":
        return
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
                ddl = f'ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(engine.dialect)}'
                if default is not None:
                    ddl += f" DEFAULT {int(default) if isinstance(default, bool) else repr(default)}"
                conn.execute(text(ddl))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()
    yield


app = FastAPI(title="Raskl", docs_url="/api/docs" if settings.demo_mode else None, lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, same_site="lax", max_age=60 * 60 * 12)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

app.include_router(public.router)
app.include_router(auth.router)
app.include_router(collector.router)
app.include_router(point.router)
app.include_router(partner.router)
app.include_router(admin.router)


@app.get("/health", tags=["assistant"])
async def health_check():
    """State of the database and of each assistant engine (online Gemini, local Ollama)."""
    from fastapi.responses import JSONResponse

    from app.assistant.health import health
    res = await health()
    return JSONResponse(res, status_code=200 if res["status"] != "down" else 503)


@app.exception_handler(LoginRequired)
async def _login_required(request: Request, _exc: LoginRequired):
    target = "/auth/login"
    if is_htmx(request):
        resp = RedirectResponse(target, status_code=303)
        resp.headers["HX-Redirect"] = target
        return resp
    return RedirectResponse(target, status_code=303)
