"""FastAPI application entrypoint for localhost development."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import initialize_app_state, router
from backend.config import settings

# SlowAPI imports for rate limiting
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address)

@asynccontextmanager
async def lifespan(application: FastAPI):
    """Application lifespan: initialize on startup, cleanup on shutdown."""
    initialize_app_state()
    yield

app = FastAPI(
    title="Conversational AI Workspace",
    description="AI document workspace API for conversational document intelligence",
    version="1.0.0",
    lifespan=lifespan,
)

# Attach limiter to FastAPI app
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept"],
)

@app.get("/")
async def root() -> dict[str, str]:
    return {
        "status": "ok",
        "message": "Conversational AI Workspace backend is running.",
        "health": "/health",
    }

app.include_router(router)
