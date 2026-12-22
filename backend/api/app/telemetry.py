"""OpenTelemetry instrumentation for AnubisShield API."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.config import settings


def setup_telemetry() -> None:
    """Initialize OpenTelemetry tracing and metrics."""
    # Create resource identifying the service
    resource = Resource.create({
        SERVICE_NAME: "anubis-api",
        "service.version": settings.app_version if hasattr(settings, 'app_version') else "0.1.0",
        "deployment.environment": settings.environment,
    })

    # Initialize tracer provider
    tracer_provider = TracerProvider(resource=resource)
    trace.set_tracer_provider(tracer_provider)

    # Configure OTLP exporter for traces
    otlp_endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318/v1/traces")
    otlp_exporter = OTLPSpanExporter(endpoint=otlp_endpoint)
    span_processor = BatchSpanProcessor(otlp_exporter)
    tracer_provider.add_span_processor(span_processor)

    # Configure Prometheus metrics exporter
    prometheus_reader = PrometheusMetricReader()
    meter_provider = MeterProvider(resource=resource, metric_readers=[prometheus_reader])

    # Auto-instrument FastAPI
    FastAPIInstrumentor.instrument_app(None)  # Will be called with app later

    # Auto-instrument SQLAlchemy
    SQLAlchemyInstrumentor().instrument(enable_commenter=True)

    # Auto-instrument HTTPX
    HTTPXClientInstrumentor().instrument()

    # Store meter provider for later access
    from opentelemetry.metrics import set_meter_provider
    set_meter_provider(meter_provider)


def instrument_app(app) -> None:
    """Instrument a FastAPI app with OpenTelemetry."""
    # Add ASGI middleware for request/response tracing
    app.add_middleware(OpenTelemetryMiddleware)

    # Auto-instrument FastAPI routes
    FastAPIInstrumentor.instrument_app(app)


@asynccontextmanager
async def telemetry_lifespan(app) -> AsyncGenerator[None, None]:
    """Lifespan context manager for telemetry setup/teardown."""
    # Setup telemetry on startup
    setup_telemetry()
    instrument_app(app)

    # Get tracer for custom spans
    tracer = trace.get_tracer(__name__)

    yield

    # Shutdown telemetry on shutdown
    trace.get_tracer_provider().shutdown()
    from opentelemetry.metrics import get_meter_provider
    get_meter_provider().shutdown()


def get_tracer(name: str):
    """Get a tracer for custom spans."""
    return trace.get_tracer(name)