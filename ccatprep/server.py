"""FastAPI app: auto-mounted api/*.py routers, static web/ with SPA fallback."""
from __future__ import annotations

import importlib
import logging
import pkgutil
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import __version__, api, config, db

log = logging.getLogger("ccatprep")

NO_WEB_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>CCAT Prep</title>
<style>body{font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;background:#f5f7fb;color:#1c2333}
main{max-width:34rem;padding:2rem;border-radius:12px;background:#fff;box-shadow:0 6px 24px #1c233318}code{background:#eef1f7;padding:.1rem .3rem;border-radius:4px}</style>
</head><body><main><h1>The web app is not installed yet</h1>
<p>The server is running, but <code>web/index.html</code> is missing.</p>
<p>The API is up at <code>/api/health</code>.</p></main></body></html>"""

NO_CACHE_SUFFIXES = (".html", ".js", ".css")


def _loopback(host: str | None) -> bool:
    return host in ("127.0.0.1", "localhost", "::1", "testclient")


def _origin_ok(origin: str) -> bool:
    try:
        return _loopback(urlparse(origin).hostname)
    except ValueError:
        return False


def _host_ok(host: str | None) -> bool:
    # Blocks DNS rebinding: a rebound name still arrives with its own Host header.
    if not host:
        return True
    try:
        parsed = urlparse(f"//{host}")
        return _loopback(parsed.hostname) and parsed.port in (None, config.port())
    except ValueError:
        return False


def _mount_routers(app: FastAPI) -> None:
    for module in sorted(pkgutil.iter_modules(api.__path__), key=lambda m: m.name):
        mod = importlib.import_module(f"{api.__name__}.{module.name}")
        router = getattr(mod, "router", None)
        if router is not None:
            app.include_router(router)


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        db.init_db()
        try:
            seed = importlib.import_module("ccatprep.seed")
        except ModuleNotFoundError as exc:
            if exc.name != "ccatprep.seed":
                raise
            log.warning("ccatprep.seed not found; skipping content seeding")
        else:
            seed.seed_all()
        yield

    app = FastAPI(title="CCAT Prep", version=__version__, docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    # Loopback-only listener, but a page on another site could still post to it.
    @app.middleware("http")
    async def same_machine_only(request: Request, call_next):
        if not _host_ok(request.headers.get("host")):
            return JSONResponse({"detail": "Requests must use the local address."}, status_code=403)
        origin = request.headers.get("origin")
        if origin and not _origin_ok(origin):
            return JSONResponse({"detail": "Requests from other websites are not allowed."}, status_code=403)
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_r: Request, exc: RequestValidationError):
        parts = [f"{'.'.join(str(x) for x in e.get('loc', []) if x != 'body') or 'body'}: {e.get('msg')}" for e in exc.errors()]
        return JSONResponse({"detail": "Invalid request: " + "; ".join(parts)}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_r: Request, exc: StarletteHTTPException):
        return JSONResponse({"detail": str(exc.detail)}, status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def crash(_r: Request, exc: Exception):
        log.exception("Unexpected error")
        return JSONResponse({"detail": "Something went wrong inside CCAT Prep."}, status_code=500)

    @app.get("/api/health")
    def health():
        try:
            conn = db.get_conn()
            conn.execute("SELECT 1 FROM profile")
            conn.close()
            db_ok = True
        except Exception:  # noqa: BLE001
            db_ok = False
        return {"ok": db_ok, "version": __version__, "db": db_ok}

    _mount_routers(app)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    def api_not_found(rest: str):
        return JSONResponse({"detail": f"No API at /api/{rest}."}, status_code=404)

    web = config.WEB_DIR.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        index = web / "index.html"
        if not index.is_file():
            return HTMLResponse(NO_WEB_PAGE)
        headers = {"Cache-Control": "no-cache"}
        if path:
            candidate = (web / path).resolve()
            if candidate.is_file() and candidate.is_relative_to(web):
                return FileResponse(candidate, headers=headers if candidate.suffix in NO_CACHE_SUFFIXES else None)
            if "." in path.rsplit("/", 1)[-1]:
                return JSONResponse({"detail": f"Nothing here: /{path}"}, status_code=404)
        return FileResponse(index, headers=headers)

    return app
