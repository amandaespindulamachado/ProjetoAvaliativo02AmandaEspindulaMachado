"""OpenTelemetry tracing for the e-commerce support agent."""
from __future__ import annotations

import os
import sys
from contextlib import contextmanager
from typing import Iterator, Optional

try:
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

    _OTEL_AVAILABLE = True
except ImportError:
    _OTEL_AVAILABLE = False

_tracer: Optional[object] = None
_tracer_initialized: bool = False
_init_error: Optional[str] = None


def init_tracer(service_name: str | None = None) -> object:
    """Initialize OpenTelemetry tracer and return it.

    Falls back to ConsoleSpanExporter unless OTEL_EXPORTER_OTLP_ENDPOINT is set.
    Raises RuntimeError on failure (cause printed to stderr).
    """
    global _tracer, _tracer_initialized, _init_error

    if _tracer is not None:
        return _tracer

    if not _OTEL_AVAILABLE:
        _init_error = "opentelemetry packages not installed"
        print(f"FATAL: {_init_error}", file=sys.stderr)
        raise RuntimeError(_init_error)

    try:
        svc = service_name or os.getenv("OTEL_SERVICE_NAME", "ecommerce-support-agent")
        provider = TracerProvider()

        otlp_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "")
        if otlp_endpoint:
            try:
                from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
                    OTLPSpanExporter,
                )

                provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint)))
            except ImportError:
                provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
        else:
            provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

        trace.set_tracer_provider(provider)
        _tracer = trace.get_tracer(svc)
        _tracer_initialized = True
        return _tracer

    except Exception as exc:
        _init_error = str(exc)
        print(f"FATAL: Failed to initialize Tracer: {exc}", file=sys.stderr)
        raise RuntimeError(f"Tracer init failed: {exc}") from exc


def get_tracer() -> object:
    """Return the global tracer, initializing if needed."""
    if _tracer is None:
        return init_tracer()
    return _tracer


@contextmanager
def node_span(node_name: str, ticket_id: str, trace_id: str) -> Iterator[None]:
    """Context manager that wraps a node execution in an OTel span."""
    if not _OTEL_AVAILABLE or _tracer is None:
        yield
        return

    tracer_obj = _tracer
    with tracer_obj.start_as_current_span(  # type: ignore[union-attr]
        name=node_name,
        attributes={
            "ticket.id": ticket_id,
            "trace.id": trace_id,
            "node.name": node_name,
        },
    ):
        yield


def tracer_status() -> bool:
    """Return True if the tracer has been successfully initialized."""
    return _tracer_initialized and _init_error is None
