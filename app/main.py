import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from qdrant_client import QdrantClient

from app.auth import parse_public_api_keys
from app.config import settings
from app.db import ping
from app.routers import advisory, diagnose, environment, public

logger = logging.getLogger(__name__)


def _log_startup_config() -> None:
    """Fail loudly at boot on demo-hostile misconfiguration (Day 7 S7.5).

    A stale .env (e.g. the Day-5-era singular PUBLIC_API_KEY) resolves to zero
    keys and every /v1/public/* request would 401 silently - warn instead.
    """
    provisioned = parse_public_api_keys(settings.public_api_keys)
    if not provisioned:
        logger.warning(
            "PUBLIC_API_KEYS resolves to 0 agency keys: every /v1/public/* "
            "request will be rejected with 401. If you expect interop routes to "
            "work, check .env for the old singular PUBLIC_API_KEY variable or a "
            "missing PUBLIC_API_KEYS entry (format: label:secret,label:secret)."
        )
    else:
        logger.info(
            "Public interop routes provisioned with %d public API key(s) for "
            "agencies: %s. Rate limit: %s/min per key (0 disables).",
            len(provisioned),
            ", ".join(sorted(set(provisioned.values()))),
            settings.public_rate_limit_per_minute,
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    _log_startup_config()
    yield


app = FastAPI(
    title="BRICS AgriN API",
    version="0.1.0",
    description=(
        "Interoperable Digital Agriculture Network - modular monolith MVP. "
        "Day 1 contract stubs for diagnose, environment, advisory, and public DPG routes."
    ),
    lifespan=lifespan,
)

app.include_router(diagnose.router)
app.include_router(environment.router)
app.include_router(advisory.router)
app.include_router(public.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def check_qdrant() -> bool:
    try:
        client = QdrantClient(
            url=settings.qdrant_url, api_key=settings.qdrant_api_key or None
        )
        client.get_collections()
        return True
    except Exception:
        return False


@app.get("/healthz", tags=["health"])
async def healthz():
    db_ok = ping()
    qdrant_ok = check_qdrant()
    if db_ok:
        return {"status": "ok", "db": True, "qdrant": qdrant_ok}
    return JSONResponse(
        status_code=503,
        content={"status": "degraded", "db": False, "qdrant": qdrant_ok},
    )
