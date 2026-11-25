"""NEXUS Phase 9 Application Entrypoint.

Starts the FastAPI server, exposes REST APIs, and serves the real frontend product.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import os

from app.api.routes import router as api_router
from app.api.security import ApiGuardMiddleware

app = FastAPI(
    title="NEXUS — Autonomous Software Engineering Platform",
    description="Phase-Aware Autonomous Software Engineering Orchestrator",
    version="0.1.0",
)

# CORS: only the dashboard origin(s) by default
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o for o in os.getenv("NEXUS_CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000").split(",") if o],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-API-Key"],
)
app.add_middleware(ApiGuardMiddleware)


@app.on_event("startup")
def _recover_interrupted_missions() -> None:
    from app.persistence.mission_repository import MissionRepository

    MissionRepository().mark_interrupted()

# Register API routes
app.include_router(api_router)

# Mount frontend static directory if present
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if frontend_dir.exists() and (frontend_dir / "index.html").exists():
    app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_frontend() -> FileResponse:
        return FileResponse(frontend_dir / "index.html")
