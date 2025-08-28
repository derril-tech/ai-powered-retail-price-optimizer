"""
Prometheus metrics endpoints for the AI-Powered Retail Price Optimizer.
"""

from typing import Dict, Any, List
from fastapi import APIRouter, Response
from fastapi.responses import PlainTextResponse
import logging
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, Gauge, Summary
from packages.shared.telemetry import get_metrics_collector

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/metrics", tags=["metrics"])

# Create a custom registry for our metrics
registry = CollectorRegistry()

# Define Prometheus metrics
http_requests_total = Counter(
    'http_requests_total',
    'Total number of HTTP requests',
    ['method', 'endpoint', 'status_code'],
    registry=registry
)

http_request_duration_seconds = Histogram(
    'http_request_duration_seconds',
    'HTTP request duration in seconds',
    ['method', 'endpoint'],
    registry=registry
)

optimizations_total = Counter(
    'optimizations_total',
    'Total number of optimization runs',
    ['organization_id', 'status'],
    registry=registry
)

recommendations_total = Counter(
    'recommendations_total',
    'Total number of recommendations generated',
    ['organization_id', 'status'],
    registry=registry
)

publishes_total = Counter(
    'publishes_total',
    'Total number of price publishes',
    ['organization_id', 'status'],
    registry=registry
)

simulations_total = Counter(
    'simulations_total',
    'Total number of simulations run',
    ['organization_id', 'status'],
    registry=registry
)

worker_job_duration_seconds = Histogram(
    'worker_job_duration_seconds',
    'Worker job duration in seconds',
    ['worker_type', 'organization_id'],
    registry=registry
)

cache_hit_ratio = Gauge(
    'cache_hit_ratio',
    'Cache hit ratio',
    ['cache_type'],
    registry=registry
)

errors_total = Counter(
    'errors_total',
    'Total number of errors',
    ['error_type', 'organization_id'],
    registry=registry
)

# Business KPIs
revenue_impact = Gauge(
    'revenue_impact',
    'Revenue impact from optimizations',
    ['organization_id', 'period'],
    registry=registry
)

profit_improvement = Gauge(
    'profit_improvement',
    'Profit improvement percentage',
    ['organization_id', 'period'],
    registry=registry
)

active_experiments = Gauge(
    'active_experiments',
    'Number of active experiments',
    ['organization_id'],
    registry=registry
)

products_optimized = Gauge(
    'products_optimized',
    'Number of products optimized',
    ['organization_id'],
    registry=registry
)

# System metrics
database_connections = Gauge(
    'database_connections',
    'Number of active database connections',
    ['database'],
    registry=registry
)

redis_connections = Gauge(
    'redis_connections',
    'Number of active Redis connections',
    ['redis_instance'],
    registry=registry
)

nats_messages_processed = Counter(
    'nats_messages_processed',
    'Total number of NATS messages processed',
    ['worker_type', 'message_type'],
    registry=registry
)

# Performance metrics
optimization_queue_size = Gauge(
    'optimization_queue_size',
    'Number of optimizations in queue',
    ['organization_id'],
    registry=registry
)

publish_queue_size = Gauge(
    'publish_queue_size',
    'Number of publishes in queue',
    ['organization_id'],
    registry=registry
)

worker_memory_usage_bytes = Gauge(
    'worker_memory_usage_bytes',
    'Worker memory usage in bytes',
    ['worker_type'],
    registry=registry
)

worker_cpu_usage_percent = Gauge(
    'worker_cpu_usage_percent',
    'Worker CPU usage percentage',
    ['worker_type'],
    registry=registry
)


@router.get("/prometheus", response_class=PlainTextResponse)
async def get_prometheus_metrics():
    """Get Prometheus metrics"""
    try:
        # Update metrics from OpenTelemetry collector if available
        await _update_metrics_from_otel()
        
        # Generate Prometheus format
        metrics_data = generate_latest(registry)
        return PlainTextResponse(
            content=metrics_data,
            media_type=CONTENT_TYPE_LATEST
        )
    except Exception as e:
        logger.error(f"Failed to generate Prometheus metrics: {e}")
        return PlainTextResponse(
            content="# Error generating metrics\n",
            status_code=500
        )


@router.get("/health")
async def get_metrics_health():
    """Get metrics health status"""
    try:
        # Check if we can generate metrics
        generate_latest(registry)
        
        return {
            "status": "healthy",
            "metrics_available": True,
            "registry_size": len(registry._collector_to_names)
        }
    except Exception as e:
        logger.error(f"Metrics health check failed: {e}")
        return {
            "status": "unhealthy",
            "metrics_available": False,
            "error": str(e)
        }


@router.get("/summary")
async def get_metrics_summary():
    """Get a summary of available metrics"""
    try:
        # Get all metric families
        metric_families = registry._collector_to_names
        
        summary = {
            "total_metrics": len(metric_families),
            "metric_types": {
                "counter": 0,
                "gauge": 0,
                "histogram": 0,
                "summary": 0
            },
            "metrics": []
        }
        
        for collector, names in metric_families.items():
            for name in names:
                metric_info = {
                    "name": name,
                    "type": type(collector).__name__.lower(),
                    "help": getattr(collector, '_documentation', ''),
                    "labels": list(getattr(collector, '_labelnames', []))
                }
                summary["metrics"].append(metric_info)
                
                # Count by type
                metric_type = metric_info["type"]
                if metric_type in summary["metric_types"]:
                    summary["metric_types"][metric_type] += 1
        
        return summary
    except Exception as e:
        logger.error(f"Failed to get metrics summary: {e}")
        return {
            "error": str(e),
            "total_metrics": 0
        }


async def _update_metrics_from_otel():
    """Update Prometheus metrics from OpenTelemetry collector"""
    try:
        metrics_collector = get_metrics_collector()
        if not metrics_collector:
            return
        
        # This would typically involve reading from the OpenTelemetry meter
        # and updating the corresponding Prometheus metrics
        # For now, we'll just log that this is where the integration would happen
        logger.debug("Updating metrics from OpenTelemetry collector")
        
    except Exception as e:
        logger.warning(f"Failed to update metrics from OpenTelemetry: {e}")


# Helper functions for updating metrics
def record_http_request(method: str, endpoint: str, status_code: int, duration: float):
    """Record HTTP request metrics"""
    http_requests_total.labels(method=method, endpoint=endpoint, status_code=str(status_code)).inc()
    http_request_duration_seconds.labels(method=method, endpoint=endpoint).observe(duration)


def record_optimization(organization_id: str, status: str = "success"):
    """Record optimization metrics"""
    optimizations_total.labels(organization_id=organization_id, status=status).inc()


def record_recommendation(organization_id: str, status: str = "success"):
    """Record recommendation metrics"""
    recommendations_total.labels(organization_id=organization_id, status=status).inc()


def record_publish(organization_id: str, status: str = "success"):
    """Record publish metrics"""
    publishes_total.labels(organization_id=organization_id, status=status).inc()


def record_simulation(organization_id: str, status: str = "success"):
    """Record simulation metrics"""
    simulations_total.labels(organization_id=organization_id, status=status).inc()


def record_worker_job(worker_type: str, organization_id: str, duration: float):
    """Record worker job metrics"""
    worker_job_duration_seconds.labels(worker_type=worker_type, organization_id=organization_id).observe(duration)


def set_cache_hit_ratio(cache_type: str, ratio: float):
    """Set cache hit ratio"""
    cache_hit_ratio.labels(cache_type=cache_type).set(ratio)


def record_error(error_type: str, organization_id: str = "unknown"):
    """Record error metrics"""
    errors_total.labels(error_type=error_type, organization_id=organization_id).inc()


def set_revenue_impact(organization_id: str, period: str, impact: float):
    """Set revenue impact metric"""
    revenue_impact.labels(organization_id=organization_id, period=period).set(impact)


def set_profit_improvement(organization_id: str, period: str, improvement: float):
    """Set profit improvement metric"""
    profit_improvement.labels(organization_id=organization_id, period=period).set(improvement)


def set_active_experiments(organization_id: str, count: int):
    """Set active experiments metric"""
    active_experiments.labels(organization_id=organization_id).set(count)


def set_products_optimized(organization_id: str, count: int):
    """Set products optimized metric"""
    products_optimized.labels(organization_id=organization_id).set(count)


def set_database_connections(database: str, count: int):
    """Set database connections metric"""
    database_connections.labels(database=database).set(count)


def set_redis_connections(redis_instance: str, count: int):
    """Set Redis connections metric"""
    redis_connections.labels(redis_instance=redis_instance).set(count)


def record_nats_message(worker_type: str, message_type: str):
    """Record NATS message processing"""
    nats_messages_processed.labels(worker_type=worker_type, message_type=message_type).inc()


def set_optimization_queue_size(organization_id: str, size: int):
    """Set optimization queue size"""
    optimization_queue_size.labels(organization_id=organization_id).set(size)


def set_publish_queue_size(organization_id: str, size: int):
    """Set publish queue size"""
    publish_queue_size.labels(organization_id=organization_id).set(size)


def set_worker_memory_usage(worker_type: str, usage_bytes: int):
    """Set worker memory usage"""
    worker_memory_usage_bytes.labels(worker_type=worker_type).set(usage_bytes)


def set_worker_cpu_usage(worker_type: str, usage_percent: float):
    """Set worker CPU usage"""
    worker_cpu_usage_percent.labels(worker_type=worker_type).set(usage_percent)
