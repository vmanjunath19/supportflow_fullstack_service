import os
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter(tags=["Health"])

SERVICE_NAME = "supportflow-automation-service"
SERVICE_VERSION = "0.1.0"

SLA_POLL_INTERVAL_SECONDS = int(os.getenv("SLA_POLL_INTERVAL_SECONDS", "60"))
RETRY_POLL_INTERVAL_SECONDS = int(os.getenv("RETRY_POLL_INTERVAL_SECONDS", "30"))


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    sla_worker_running: bool
    sla_poll_interval_seconds: int
    retry_poll_interval_seconds: int
    timestamp_utc: str


@router.get("/", summary="Root Service Status")
async def root(request: Request) -> dict[str, str]:
    return {
        "status": "ok",
        "service": request.app.title,
        "version": request.app.version,
        "health": "/health",
        "docs": "/docs",
    }


@router.get("/health", response_model=HealthResponse)
async def health_check(request: Request) -> HealthResponse:
    scheduler = getattr(request.app.state, "scheduler", None)
    return HealthResponse(
        status="ok",
        service=request.app.title or SERVICE_NAME,
        version=request.app.version or SERVICE_VERSION,
        sla_worker_running=bool(scheduler and scheduler.running),
        sla_poll_interval_seconds=SLA_POLL_INTERVAL_SECONDS,
        retry_poll_interval_seconds=RETRY_POLL_INTERVAL_SECONDS,
        timestamp_utc=datetime.now(UTC).isoformat(),
    )