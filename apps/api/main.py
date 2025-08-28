"""
Main FastAPI Application

This module sets up the FastAPI application with all middleware, routes, and configurations.
"""

import os
from contextlib import asynccontextmanager
from typing import Dict, List

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from apps.api.middleware.security import SecurityConfig, SecurityMiddleware
from apps.api.routes import analytics, cache, guardrails, metrics, reports, simulation, demo_tenant, pricing
from packages.shared.cache import get_cache_service, init_cache_service
from packages.shared.database import get_database_session, init_database
from packages.shared.guardrails import get_guardrails_service, init_guardrails_service
from packages.shared.telemetry import get_telemetry_service, init_telemetry_service

# Configure structured logging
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
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    logger.info("Starting up AI-Powered Retail Price Optimizer API")
    
    try:
        # Initialize services
        await init_database()
        await init_cache_service()
        await init_telemetry_service()
        await init_guardrails_service()
        
        logger.info("All services initialized successfully")
        
    except Exception as e:
        logger.error("Failed to initialize services", error=str(e))
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down AI-Powered Retail Price Optimizer API")
    
    try:
        # Cleanup services
        cache_service = get_cache_service()
        if cache_service:
            await cache_service.close()
        
        telemetry_service = get_telemetry_service()
        if telemetry_service:
            await telemetry_service.close()
        
        guardrails_service = get_guardrails_service()
        if guardrails_service:
            await guardrails_service.close()
        
        logger.info("All services cleaned up successfully")
        
    except Exception as e:
        logger.error("Error during shutdown", error=str(e))


# Create FastAPI application
app = FastAPI(
    title="AI-Powered Retail Price Optimizer API",
    description="API for retail price optimization using AI and machine learning",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Security configuration
security_config = SecurityConfig(
    # CORS settings
    allowed_origins=[
        "http://localhost:3000",
        "https://localhost:3000",
        "http://localhost:8080",
        "https://localhost:8080"
    ],
    allowed_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allowed_headers=[
        "Content-Type",
        "Authorization",
        "X-Requested-With",
        "X-Tenant-ID",
        "X-User-ID",
        "X-Session-ID",
        "X-CSRF-Token"
    ],
    allow_credentials=True,
    
    # CSRF settings
    enable_csrf=True,
    csrf_token_header="X-CSRF-Token",
    csrf_cookie_name="csrf_token",
    csrf_token_length=32,
    csrf_token_ttl=3600,  # 1 hour
    
    # CSP settings
    enable_csp=True,
    csp_policy=(
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "
        "font-src 'self' data:; "
        "connect-src 'self' ws: wss:; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    ),
    csp_report_only=False,
    
    # Security headers
    enable_security_headers=True,
    hsts_max_age=31536000,  # 1 year
    hsts_include_subdomains=True,
    hsts_preload=False,
    
    # Rate limiting
    enable_rate_limiting=True,
    rate_limit_window=60,  # 1 minute
    rate_limit_max_requests=100,
    
    # Request validation
    enable_request_validation=True,
    max_request_size=10 * 1024 * 1024,  # 10MB
    allowed_content_types={
        "application/json",
        "application/x-www-form-urlencoded",
        "multipart/form-data",
        "text/plain"
    },
    
    # Excluded paths
    excluded_paths=[
        "/health",
        "/metrics",
        "/docs",
        "/redoc",
        "/openapi.json",
        "/favicon.ico"
    ]
)

# Add security middleware
app.add_middleware(SecurityMiddleware, config=security_config)

# Add CORS middleware (as backup)
app.add_middleware(
    CORSMiddleware,
    allow_origins=security_config.allowed_origins,
    allow_credentials=security_config.allow_credentials,
    allow_methods=security_config.allowed_methods,
    allow_headers=security_config.allowed_headers,
)


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler."""
    logger.error(
        "Unhandled exception",
        error=str(exc),
        path=request.url.path,
        method=request.method,
        client_ip=request.client.host if request.client else "unknown"
    )
    
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": "An unexpected error occurred"
        }
    )


# Health check endpoint
@app.get("/health")
async def health_check():
    """Health check endpoint."""
    try:
        # Check database connection
        async with get_database_session() as session:
            await session.execute("SELECT 1")
        
        # Check cache connection
        cache_service = get_cache_service()
        if cache_service:
            await cache_service.redis_client.ping()
        
        return {
            "status": "healthy",
            "services": {
                "database": "connected",
                "cache": "connected" if cache_service else "not_configured",
                "telemetry": "initialized" if get_telemetry_service() else "not_configured",
                "guardrails": "initialized" if get_guardrails_service() else "not_configured"
            }
        }
        
    except Exception as e:
        logger.error("Health check failed", error=str(e))
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "error": str(e)
            }
        )


# Include API routes
app.include_router(simulation.router, prefix="/api/v1", tags=["simulation"])
app.include_router(reports.router, prefix="/api/v1", tags=["reports"])
app.include_router(analytics.router, prefix="/api/v1", tags=["analytics"])
app.include_router(cache.router, prefix="/api/v1", tags=["cache"])
app.include_router(guardrails.router, prefix="/api/v1", tags=["guardrails"])
app.include_router(metrics.router, prefix="/api/v1", tags=["metrics"])
app.include_router(demo_tenant.router, prefix="/api/v1", tags=["demo-tenant"])
app.include_router(pricing.router, prefix="/api/v1", tags=["pricing"])


# Root endpoint
@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "AI-Powered Retail Price Optimizer API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
