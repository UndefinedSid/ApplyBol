from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.form_map import router as form_map_router
from app.api.v1.onboard import router as onboard_router
from app.core.config import get_settings
from app.db.database import init_db

settings = get_settings()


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


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """Liveness/readiness endpoint for Docker and load balancers."""
    return {"status": "ok", "service": settings.app_name, "version": settings.app_version}
