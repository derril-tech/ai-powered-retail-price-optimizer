"""
OpenTelemetry instrumentation for the AI-Powered Retail Price Optimizer.

Provides:
- Distributed tracing across services
- Metrics collection for KPIs and performance
- Structured logging with correlation IDs
- Automatic instrumentation for FastAPI, SQLAlchemy, Redis, NATS
"""

import os
import logging
from typing import Optional, Dict, Any, List
from contextlib import asynccontextmanager
from datetime import datetime

# OpenTelemetry imports
from opentelemetry import trace, metrics
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader, ConsoleMetricExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.asyncio import AsyncioInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor

# Structured logging
import structlog
from structlog.stdlib import LoggerFactory

logger = logging.getLogger(__name__)


class TelemetryConfig:
    """Configuration for OpenTelemetry instrumentation"""
    
    def __init__(
        self,
        service_name: str,
        service_version: str = "1.0.0",
        environment: str = "development",
        otlp_endpoint: Optional[str] = None,
        enable_console_export: bool = True,
        enable_metrics: bool = True,
        enable_traces: bool = True,
        enable_logs: bool = True,
        sample_rate: float = 1.0,
        max_attributes: int = 32,
        max_events: int = 128,
        max_links: int = 32,
    ):
        self.service_name = service_name
        self.service_version = service_version
        self.environment = environment
        self.otlp_endpoint = otlp_endpoint or os.getenv("OTLP_ENDPOINT")
        self.enable_console_export = enable_console_export
        self.enable_metrics = enable_metrics
        self.enable_traces = enable_traces
        self.enable_logs = enable_logs
        self.sample_rate = sample_rate
        self.max_attributes = max_attributes
        self.max_events = max_events
        self.max_links = max_links


class TelemetryService:
    """Main telemetry service for managing OpenTelemetry instrumentation"""
    
    def __init__(self, config: TelemetryConfig):
        self.config = config
        self.tracer_provider: Optional[TracerProvider] = None
        self.meter_provider: Optional[MeterProvider] = None
        self.tracer: Optional[trace.Tracer] = None
        self.meter: Optional[metrics.Meter] = None
        self._initialized = False
    
    def initialize(self):
        """Initialize OpenTelemetry instrumentation"""
        if self._initialized:
            return
        
        # Create resource with service information
        resource = Resource.create({
            "service.name": self.config.service_name,
            "service.version": self.config.service_version,
            "service.instance.id": f"{self.config.service_name}-{os.getpid()}",
            "deployment.environment": self.config.environment,
        })
        
        # Initialize tracing
        if self.config.enable_traces:
            self._setup_tracing(resource)
        
        # Initialize metrics
        if self.config.enable_metrics:
            self._setup_metrics(resource)
        
        # Initialize logging
        if self.config.enable_logs:
            self._setup_logging()
        
        # Initialize automatic instrumentation
        self._setup_auto_instrumentation()
        
        self._initialized = True
        logger.info(f"Telemetry initialized for {self.config.service_name}")
    
    def _setup_tracing(self, resource: Resource):
        """Setup tracing with TracerProvider"""
        self.tracer_provider = TracerProvider(
            resource=resource,
            sampler=trace.sampling.ParentBased(
                trace.sampling.TraceIdRatioBased(self.config.sample_rate)
            )
        )
        
        # Add span processors
        if self.config.enable_console_export:
            self.tracer_provider.add_span_processor(
                BatchSpanProcessor(ConsoleSpanExporter())
            )
        
        if self.config.otlp_endpoint:
            try:
                otlp_exporter = OTLPSpanExporter(endpoint=self.config.otlp_endpoint)
                self.tracer_provider.add_span_processor(
                    BatchSpanProcessor(otlp_exporter)
                )
            except Exception as e:
                logger.warning(f"Failed to setup OTLP exporter: {e}")
        
        # Set global tracer provider
        trace.set_tracer_provider(self.tracer_provider)
        self.tracer = trace.get_tracer(self.config.service_name)
    
    def _setup_metrics(self, resource: Resource):
        """Setup metrics with MeterProvider"""
        readers = []
        
        if self.config.enable_console_export:
            readers.append(
                PeriodicExportingMetricReader(
                    ConsoleMetricExporter(),
                    export_interval_millis=5000
                )
            )
        
        if self.config.otlp_endpoint:
            try:
                otlp_exporter = OTLPMetricExporter(endpoint=self.config.otlp_endpoint)
                readers.append(
                    PeriodicExportingMetricReader(
                        otlp_exporter,
                        export_interval_millis=5000
                    )
                )
            except Exception as e:
                logger.warning(f"Failed to setup OTLP metrics exporter: {e}")
        
        if readers:
            self.meter_provider = MeterProvider(
                resource=resource,
                metric_readers=readers
            )
            metrics.set_meter_provider(self.meter_provider)
            self.meter = metrics.get_meter(self.config.service_name)
    
    def _setup_logging(self):
        """Setup structured logging with correlation IDs"""
        # Configure structlog
        structlog.configure(
            processors=[
                structlog.stdlib.filter_by_level,
                structlog.stdlib.add_logger_name,
                structlog.stdlib.add_log_level,
                structlog.stdlib.PositionalArgumentsFormatter(),
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.StackInfoRenderer(),
                structlog.processors.format_exc_info,
                structlog.processors.UnicodeDecoder(),
                structlog.processors.JSONRenderer()
            ],
            context_class=dict,
            logger_factory=LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )
        
        # Setup logging instrumentation
        LoggingInstrumentor().instrument(
            set_logging_format=True,
            log_level=logging.INFO
        )
    
    def _setup_auto_instrumentation(self):
        """Setup automatic instrumentation for common libraries"""
        try:
            # FastAPI instrumentation
            FastAPIInstrumentor().instrument(
                max_attributes=self.config.max_attributes,
                max_events=self.config.max_events,
                max_links=self.config.max_links,
            )
        except Exception as e:
            logger.warning(f"Failed to instrument FastAPI: {e}")
        
        try:
            # SQLAlchemy instrumentation
            SQLAlchemyInstrumentor().instrument(
                enable_commenter=True,
                commenter_options={},
            )
        except Exception as e:
            logger.warning(f"Failed to instrument SQLAlchemy: {e}")
        
        try:
            # Redis instrumentation
            RedisInstrumentor().instrument()
        except Exception as e:
            logger.warning(f"Failed to instrument Redis: {e}")
        
        try:
            # HTTPX instrumentation
            HTTPXClientInstrumentor().instrument()
        except Exception as e:
            logger.warning(f"Failed to instrument HTTPX: {e}")
        
        try:
            # Asyncio instrumentation
            AsyncioInstrumentor().instrument()
        except Exception as e:
            logger.warning(f"Failed to instrument Asyncio: {e}")
    
    def get_tracer(self) -> Optional[trace.Tracer]:
        """Get the tracer instance"""
        return self.tracer
    
    def get_meter(self) -> Optional[metrics.Meter]:
        """Get the meter instance"""
        return self.meter
    
    def shutdown(self):
        """Shutdown telemetry services"""
        if self.tracer_provider:
            self.tracer_provider.shutdown()
        
        if self.meter_provider:
            self.meter_provider.shutdown()
        
        logger.info("Telemetry shutdown complete")


class MetricsCollector:
    """Helper class for collecting common metrics"""
    
    def __init__(self, meter: metrics.Meter):
        self.meter = meter
        self._setup_metrics()
    
    def _setup_metrics(self):
        """Setup common metrics"""
        # Request metrics
        self.request_counter = self.meter.create_counter(
            name="http_requests_total",
            description="Total number of HTTP requests",
            unit="1"
        )
        
        self.request_duration = self.meter.create_histogram(
            name="http_request_duration_seconds",
            description="HTTP request duration in seconds",
            unit="s"
        )
        
        # Business metrics
        self.optimization_counter = self.meter.create_counter(
            name="optimizations_total",
            description="Total number of optimization runs",
            unit="1"
        )
        
        self.recommendation_counter = self.meter.create_counter(
            name="recommendations_total",
            description="Total number of recommendations generated",
            unit="1"
        )
        
        self.publish_counter = self.meter.create_counter(
            name="publishes_total",
            description="Total number of price publishes",
            unit="1"
        )
        
        self.simulation_counter = self.meter.create_counter(
            name="simulations_total",
            description="Total number of simulations run",
            unit="1"
        )
        
        # Performance metrics
        self.worker_job_duration = self.meter.create_histogram(
            name="worker_job_duration_seconds",
            description="Worker job duration in seconds",
            unit="s"
        )
        
        self.cache_hit_ratio = self.meter.create_gauge(
            name="cache_hit_ratio",
            description="Cache hit ratio",
            unit="1"
        )
        
        # Error metrics
        self.error_counter = self.meter.create_counter(
            name="errors_total",
            description="Total number of errors",
            unit="1"
        )
    
    def record_request(self, method: str, path: str, status_code: int, duration: float):
        """Record HTTP request metrics"""
        attributes = {
            "http.method": method,
            "http.route": path,
            "http.status_code": status_code,
        }
        
        self.request_counter.add(1, attributes)
        self.request_duration.record(duration, attributes)
    
    def record_optimization(self, organization_id: str, product_count: int, duration: float):
        """Record optimization metrics"""
        attributes = {
            "organization_id": organization_id,
            "product_count": product_count,
        }
        
        self.optimization_counter.add(1, attributes)
        self.worker_job_duration.record(duration, attributes)
    
    def record_recommendation(self, organization_id: str, recommendation_count: int):
        """Record recommendation metrics"""
        attributes = {
            "organization_id": organization_id,
        }
        
        self.recommendation_counter.add(recommendation_count, attributes)
    
    def record_publish(self, organization_id: str, success: bool, product_count: int):
        """Record publish metrics"""
        attributes = {
            "organization_id": organization_id,
            "success": success,
            "product_count": product_count,
        }
        
        self.publish_counter.add(1, attributes)
    
    def record_simulation(self, organization_id: str, scenario_count: int, duration: float):
        """Record simulation metrics"""
        attributes = {
            "organization_id": organization_id,
            "scenario_count": scenario_count,
        }
        
        self.simulation_counter.add(1, attributes)
        self.worker_job_duration.record(duration, attributes)
    
    def record_error(self, error_type: str, organization_id: Optional[str] = None):
        """Record error metrics"""
        attributes = {
            "error.type": error_type,
        }
        if organization_id:
            attributes["organization_id"] = organization_id
        
        self.error_counter.add(1, attributes)
    
    def set_cache_hit_ratio(self, ratio: float):
        """Set cache hit ratio"""
        self.cache_hit_ratio.set(ratio)


class TracingHelper:
    """Helper class for creating spans and adding context"""
    
    def __init__(self, tracer: trace.Tracer):
        self.tracer = tracer
    
    @asynccontextmanager
    async def span(self, name: str, attributes: Optional[Dict[str, Any]] = None):
        """Create a span with automatic context management"""
        with self.tracer.start_as_current_span(name, attributes=attributes or {}) as span:
            try:
                yield span
            except Exception as e:
                span.record_exception(e)
                span.set_status(trace.Status(trace.StatusCode.ERROR, str(e)))
                raise
    
    def add_event(self, name: str, attributes: Optional[Dict[str, Any]] = None):
        """Add an event to the current span"""
        current_span = trace.get_current_span()
        if current_span.is_recording():
            current_span.add_event(name, attributes or {})
    
    def set_attribute(self, key: str, value: Any):
        """Set an attribute on the current span"""
        current_span = trace.get_current_span()
        if current_span.is_recording():
            current_span.set_attribute(key, value)
    
    def set_status(self, status: trace.Status):
        """Set status on the current span"""
        current_span = trace.get_current_span()
        if current_span.is_recording():
            current_span.set_status(status)


# Global telemetry service instance
_telemetry_service: Optional[TelemetryService] = None
_metrics_collector: Optional[MetricsCollector] = None
_tracing_helper: Optional[TracingHelper] = None


def initialize_telemetry(config: TelemetryConfig) -> TelemetryService:
    """Initialize global telemetry service"""
    global _telemetry_service, _metrics_collector, _tracing_helper
    
    _telemetry_service = TelemetryService(config)
    _telemetry_service.initialize()
    
    if _telemetry_service.meter:
        _metrics_collector = MetricsCollector(_telemetry_service.meter)
    
    if _telemetry_service.tracer:
        _tracing_helper = TracingHelper(_telemetry_service.tracer)
    
    return _telemetry_service


def get_telemetry_service() -> Optional[TelemetryService]:
    """Get global telemetry service"""
    return _telemetry_service


def get_metrics_collector() -> Optional[MetricsCollector]:
    """Get global metrics collector"""
    return _metrics_collector


def get_tracing_helper() -> Optional[TracingHelper]:
    """Get global tracing helper"""
    return _tracing_helper


def shutdown_telemetry():
    """Shutdown global telemetry service"""
    global _telemetry_service
    if _telemetry_service:
        _telemetry_service.shutdown()
        _telemetry_service = None
