import logging
import sys

from fastapi import FastAPI

from app.api import alerts, health, rules, worker_status
from app.config import PROJECT_ROOT, get_settings

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    stream=sys.stdout,
)

_startup = logging.getLogger("app.startup")
_startup.info(
    "Startup: .env path=%s exists=%s DATABASE_URL non-empty=%s",
    PROJECT_ROOT / ".env",
    (PROJECT_ROOT / ".env").exists(),
    bool(settings.database_url and str(settings.database_url).strip()),
)

app = FastAPI(
    title="Stock Alert Monitor",
    description="Poll stock quotes and send Telegram alerts when price hits your threshold.",
    version="1.0.0",
)

app.include_router(health.router)
app.include_router(rules.router, prefix="/api/v1")
app.include_router(alerts.router, prefix="/api/v1")
app.include_router(worker_status.router, prefix="/api/v1")


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "stock-alert-monitor", "docs": "/docs"}
