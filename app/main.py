from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from qdrant_client import QdrantClient

from app.config import settings
from app.db import ping
from app.routers import advisory, diagnose, environment, public

app = FastAPI(
    title="BRICS AgriN API",
    version="0.1.0",
    description=(
        "Interoperable Digital Agriculture Network - modular monolith MVP. "
        "Day 1 contract stubs for diagnose, environment, advisory, and public DPG routes."
    ),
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
