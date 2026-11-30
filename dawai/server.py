"""Public ASGI surface for the responsive web app and both mobile platforms."""
import asyncio
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import db, push
from .api import router


@asynccontextmanager
async def lifespan(app):
    global _ready
    db.init()
    _ready = True
    job = asyncio.create_task(push.worker()) if os.getenv("DAWAI_PUSH", "0") == "1" else None
    try:
        yield
    finally:
        db.close_pool()
        if job:
            job.cancel()
            with suppress(asyncio.CancelledError):
                await job


app = FastAPI(title="Dawai Saathi", version="1.0", lifespan=lifespan)


_ready = False
STARTUP_ERROR = []


@app.middleware("http")
async def protect(request: Request, handler):
    global _ready
    if not _ready:  # serverless hosts may skip the lifespan startup; make sure tables exist once
        try:
            await asyncio.to_thread(db.init)
            _ready = True
            STARTUP_ERROR.clear()
        except Exception as exc:  # keep serving pages; report the reason at /api/health
            import logging
            logging.getLogger("dawai").exception("Database setup failed")
            STARTUP_ERROR[:] = [f"{type(exc).__name__}: {str(exc)[:300]}"]
    if request.url.path == "/api/health" and STARTUP_ERROR:
        return JSONResponse({"status": "error", "startup_error": STARTUP_ERROR[0]}, status_code=503)
    api = request.url.path.startswith("/api/")
    if api and request.method in {"POST", "PUT", "DELETE", "PATCH"}:
        origin = request.headers.get("origin")
        configured = os.getenv("DAWAI_ORIGIN")
        # Behind a proxy (Vercel, Render) the app sees http:// while the browser uses https://, so compare hosts.
        host = request.headers.get("x-forwarded-host") or request.headers.get("host") or ""
        same_host = origin and origin.split("://", 1)[-1].rstrip("/") == host
        if origin and not (origin == configured if configured else same_host):
            return JSONResponse({"detail": "Origin is not allowed"}, status_code=403)
    response = await handler(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
    if response.headers.get("content-type", "").startswith("text/html") and request.url.path not in ("/docs", "/redoc"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; media-src 'self' blob:; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
    if api:
        response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(router)
web = Path(__file__).resolve().parents[1] / "web" / "companion"
app.mount("/", StaticFiles(directory=web, html=True), name="web")
