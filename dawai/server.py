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
    db.init()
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


@app.middleware("http")
async def protect(request: Request, handler):
    api = request.url.path.startswith("/api/")
    if api and request.method in {"POST", "PUT", "DELETE", "PATCH"}:
        origin = request.headers.get("origin")
        expected = os.getenv("DAWAI_ORIGIN", str(request.base_url).rstrip("/"))
        if origin and origin != expected:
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
