from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.api.v1.form_map import router as form_map_router
from app.api.v1.onboard import router as onboard_router
from app.core.config import get_settings
from app.db.database import init_db

settings = get_settings()
STATIC_INDEX = Path(__file__).resolve().parent / "static" / "index.html"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize database tables on startup."""
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(onboard_router)
app.include_router(form_map_router)


@app.get("/", include_in_schema=False)
def serve_web_app() -> FileResponse:
    """Serve the ApplyBol interactive web copilot at the root URL."""
    return FileResponse(STATIC_INDEX)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Liveness/readiness endpoint for Docker and load balancers."""
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "asr_provider": settings.asr_provider,
        "llm_provider": settings.llm_provider,
    }
