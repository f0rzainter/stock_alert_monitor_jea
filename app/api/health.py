import logging
from typing import Any

from fastapi import APIRouter
from sqlalchemy import text

from app.db import get_session_factory

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, Any]:
    """
    Liveness + DB connectivity.

    DB access is inside this handler (not Depends(get_db)) so failures from
    create_engine / session creation are caught here. Dependency injection
    failures would otherwise surface as HTTP 500 before the route body runs.
    """
    try:
        session_factory = get_session_factory()
        db = session_factory()
        try:
            db.execute(text("SELECT 1"))
        finally:
            db.close()
    except Exception as e:
        logger.exception("Health check failed: %s", e)
        return {"status": "unhealthy", "database": "disconnected"}
    return {"status": "ok", "database": "connected"}
