"""Health check endpoint."""
from __future__ import annotations

import time

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.observability.audit_logger import audit_logger_status
from app.observability.tracer import tracer_status

router = APIRouter()
_start_time = time.time()


@router.get("/health", tags=["health"])
async def health_check():
    """Return 200 OK if all critical components are operational, 503 otherwise."""
    logger_ok = audit_logger_status()
    tracer_ok = tracer_status()

    if logger_ok and tracer_ok:
        return {"status": "ok", "uptime_seconds": int(time.time() - _start_time)}

    degraded = "audit_logger" if not logger_ok else "tracer"
    return JSONResponse(
        status_code=503,
        content={"status": "degraded", "component": degraded},
    )
