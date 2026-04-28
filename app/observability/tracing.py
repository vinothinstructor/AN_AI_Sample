from __future__ import annotations

import structlog

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)


def setup_tracing(service_name: str, otlp_endpoint: str | None, enabled: bool) -> None:
    """Configure OpenTelemetry tracing. No-op when disabled."""
    if not enabled:
        logger.debug("otel_tracing_disabled")
        return

    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)

        if otlp_endpoint:
            exporter = OTLPSpanExporter(endpoint=otlp_endpoint)
            provider.add_span_processor(BatchSpanProcessor(exporter))

        trace.set_tracer_provider(provider)
        FastAPIInstrumentor().instrument()
        HTTPXClientInstrumentor().instrument()

        logger.info("otel_tracing_configured", service=service_name, endpoint=otlp_endpoint)
    except Exception as exc:
        logger.warning("otel_tracing_setup_failed", error=str(exc))


def shutdown_tracing() -> None:
    """Flush and shut down the tracer provider."""
    try:
        from opentelemetry import trace

        provider = trace.get_tracer_provider()
        if hasattr(provider, "shutdown"):
            provider.shutdown()
    except Exception:
        pass
