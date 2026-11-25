"""NEXUS Phase 9 Application Entrypoint.

Starts the FastAPI server, exposes REST APIs, and serves the real frontend product.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router

app = FastAPI(
    title="NEXUS — Autonomous Software Engineering Platform",
    description="Phase-Aware Autonomous Software Engineering Orchestrator",
    version="0.1.0",
)

# Enable CORS for local dev / client flexibility
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routes
app.include_router(api_router)

# Mount frontend static directory if present
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if frontend_dir.exists() and (frontend_dir / "index.html").exists():
    app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_frontend() -> FileResponse:
        return FileResponse(frontend_dir / "index.html")
