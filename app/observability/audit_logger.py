"""Structured JSON audit logger for the e-commerce support agent."""
from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Optional

# ── Sensitive field detection ──────────────────────────────────────────────────
SENSITIVE_SUBSTRINGS: set[str] = {"password", "token", "secret", "key"}
SENSITIVE_EXACT: set[str] = {"cpf", "email", "credit_card", "phone"}

_logger: Optional[logging.Logger] = None
_logger_initialized: bool = False
_init_error: Optional[str] = None


def _sanitize(data: Any) -> Any:
    """Recursively redact sensitive fields from a dict/list."""
    if isinstance(data, dict):
        return {
            k: "[REDACTED]"
            if (any(s in k.lower() for s in SENSITIVE_SUBSTRINGS) or k.lower() in SENSITIVE_EXACT)
            else _sanitize(v)
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [_sanitize(item) for item in data]
    return data


class _JsonFormatter(logging.Formatter):
    """Emit log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        # Merge any extra fields attached to the record
        for attr in vars(record):
            if attr not in (
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "exc_info", "exc_text", "stack_info",
                "lineno", "funcName", "created", "msecs", "relativeCreated",
                "thread", "threadName", "processName", "process", "message",
                "taskName",
            ):
                val = getattr(record, attr)
                if not callable(val):
                    payload[attr] = val
        return json.dumps(_sanitize(payload), ensure_ascii=False)


class AuditLogger:
    """Thread-safe structured JSON audit logger."""

    def __init__(self, underlying: logging.Logger) -> None:
        self._log = underlying

    def log(
        self,
        event_type: str,
        node_name: str,
        ticket_id: str,
        trace_id: str,
        outcome: str,
        duration_ms: Optional[float] = None,
        llm_model: Optional[str] = None,
        tokens_in: Optional[int] = None,
        tokens_out: Optional[int] = None,
        **details: Any,
    ) -> None:
        """Emit a structured audit log entry."""
        extra: dict[str, Any] = {
            "event_type": event_type,
            "node_name": node_name,
            "ticket_id": ticket_id,
            "trace_id": trace_id,
            "outcome": outcome,
        }
        if duration_ms is not None:
            extra["duration_ms"] = duration_ms
        if llm_model is not None:
            extra["llm_model"] = llm_model
        if tokens_in is not None:
            extra["tokens_in"] = tokens_in
        if tokens_out is not None:
            extra["tokens_out"] = tokens_out
        if details:
            extra["details"] = _sanitize(details)

        level = logging.CRITICAL if event_type == "security_event" else logging.INFO
        self._log.log(level, event_type, extra=extra)

    def info(self, message: str, **kwargs: Any) -> None:
        self._log.info(message, extra=kwargs)

    def error(self, message: str, **kwargs: Any) -> None:
        self._log.error(message, extra=kwargs)

    def critical(self, message: str, **kwargs: Any) -> None:
        self._log.critical(message, extra=kwargs)


_audit_logger_instance: Optional[AuditLogger] = None
_start_time: float = time.time()


def init_audit_logger() -> AuditLogger:
    """Initialize and return the global AuditLogger singleton.

    Raises RuntimeError if initialization fails (logs to stderr before raising).
    """
    global _audit_logger_instance, _logger_initialized, _init_error

    if _audit_logger_instance is not None:
        return _audit_logger_instance

    try:
        level_name = os.getenv("LOG_LEVEL", "INFO").upper()
        level = getattr(logging, level_name, logging.INFO)

        logger = logging.getLogger("audit")
        logger.setLevel(level)
        logger.propagate = False

        # Always log to stdout
        stdout_handler = logging.StreamHandler(sys.stdout)
        stdout_handler.setFormatter(_JsonFormatter())
        logger.addHandler(stdout_handler)

        # Optionally log to file
        log_file = os.getenv("LOG_FILE", "")
        if log_file:
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setFormatter(_JsonFormatter())
            logger.addHandler(file_handler)

        _audit_logger_instance = AuditLogger(logger)
        _logger_initialized = True
        return _audit_logger_instance

    except Exception as exc:
        _init_error = str(exc)
        print(f"FATAL: Failed to initialize AuditLogger: {exc}", file=sys.stderr)
        raise RuntimeError(f"AuditLogger init failed: {exc}") from exc


def get_audit_logger() -> AuditLogger:
    """Return the singleton AuditLogger, initializing if needed."""
    if _audit_logger_instance is None:
        return init_audit_logger()
    return _audit_logger_instance


def audit_logger_status() -> bool:
    """Return True if the AuditLogger has been successfully initialized."""
    return _logger_initialized and _init_error is None
