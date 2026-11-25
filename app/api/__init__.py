"""app.api — REST API endpoints for the NEXUS platform."""

from app.api.routes import get_mission_service, router, set_mission_service

__all__ = ["get_mission_service", "router", "set_mission_service"]
