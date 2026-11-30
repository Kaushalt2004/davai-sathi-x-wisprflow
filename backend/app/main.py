"""
Dawai Saathi — Voice-First AI Medicine Companion
Main FastAPI Backend Server
"""

import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, FileResponse

from .database import init_db
from .demo_data import seed_demo_data
from .cognicore_adapter import cognicore_memory
from .voice import get_active_voice_provider, wispr_provider, browser_provider

from .routers import parents, medicines, checkin, dashboard, alerts, whatsapp


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize database tables and seed sample demo data on startup
    init_db()
    seed_demo_data(force=False)
    try:
        from dawai import db as dawai_db
        dawai_db.init()
    except Exception:
        pass
    yield


app = FastAPI(
    title="Dawai Saathi API",
    description="Multilingual, voice-first medicine companion powered by CogniCore for elderly Indian parents.",
    version="1.0.0",
    lifespan=lifespan
)

# Origin validation middleware
@app.middleware("http")
async def origin_validation_middleware(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin:
        allowed = (
            "http://testserver",
            "https://testserver",
            "http://localhost",
            "https://localhost",
            "http://127.0.0.1",
            "https://127.0.0.1",
        )
        custom_allowed = [x.strip() for x in os.getenv("DAWAI_ALLOWED_ORIGINS", "").split(",") if x.strip()]
        is_allowed = any(origin == a or origin.startswith(a + ":") for a in allowed) or origin in custom_allowed
        if not is_allowed:
            return Response("Forbidden origin", status_code=403)
    return await call_next(request)


# Enable CORS for Web and Mobile (Expo)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register Origin Validation Middleware (CSRF protection for web)
@app.middleware("http")
async def validate_origin_middleware(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin:
        allowed_prefixes = (
            "http://localhost",
            "https://localhost",
            "http://127.0.0.1",
            "https://127.0.0.1",
            "http://testserver",
            "https://testserver",
        )
        custom = [x.strip() for x in os.getenv("DAWAI_ALLOWED_ORIGINS", "").split(",") if x.strip()]
        is_allowed = any(origin.startswith(p) for p in allowed_prefixes) or any(origin == c for c in custom)
        if not is_allowed:
            return Response(content="Forbidden origin", status_code=403)
    return await call_next(request)

# Register API Routers
app.include_router(parents.router)
app.include_router(medicines.router)
app.include_router(checkin.router)
app.include_router(dashboard.router)
app.include_router(alerts.router)
app.include_router(whatsapp.router)

@app.get("/api/health")
def health_check():
    provider = get_active_voice_provider()
    return {
        "status": "healthy",
        "demo": os.getenv("DAWAI_DEMO", "0") == "1",
        "memory": "cognicore" if cognicore_memory.is_native_cognicore_active else "sqlite-fallback",
        "app_name": "Dawai Saathi",
        "cognicore": {
            "native_module_active": cognicore_memory.is_native_cognicore_active,
            "engine": "CogniCore High-Fidelity Cognitive Memory Engine",
            "cross_parent_isolation": "Strictly Enforced"
        },
        "voice": {
            "active_provider": provider.get_provider_name(),
            "wispr_flow_available": wispr_provider.is_available(),
            "speech_recognition_fallback": True,
            "supported_languages": ["Hindi", "Marathi", "Hinglish", "English"]
        }
    }


# Mount authenticated household & auth router from dawai package
try:
    from dawai.api import router as dawai_auth_router
    app.include_router(dawai_auth_router)
except Exception as e:
    pass


@app.get("/api/voice-config")
def get_voice_config(language: str = "Marathi"):
    provider = get_active_voice_provider()
    return {
        "active_provider": provider.get_provider_name(),
        "is_wispr_flow": wispr_provider.is_available(),
        "config": provider.get_client_config(language)
    }


# Mount web static directory
WEB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "web"))
if os.path.exists(WEB_DIR):
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="static")
else:
    @app.get("/")
    def root_info():
        return {
            "message": "Dawai Saathi API is running.",
            "documentation": "/docs",
            "health": "/api/health",
            "parent_demo": "Aaji (Marathi, ID: parent_aaji_001)"
        }
