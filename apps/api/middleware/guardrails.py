"""
FastAPI Middleware for MAP/Legal Guardrails Integration

This module provides middleware for:
- Automatic price change validation
- MAP protocol enforcement
- Audit logging for all operations
- Constraint and regulation checking
"""

import asyncio
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

import structlog
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from packages.shared.guardrails import (
    AuditEvent,
    AuditEventType,
    GuardrailsService,
    MAPRequest,
    get_guardrails_service,
)


class GuardrailsMiddleware(BaseHTTPMiddleware):
    """Middleware for automatic guardrails enforcement."""
    
    def __init__(
        self,
        app: ASGIApp,
        enable_price_validation: bool = True,
        enable_map_protocol: bool = True,
        enable_audit_logging: bool = True,
        price_validation_paths: Optional[List[str]] = None,
        map_protocol_paths: Optional[List[str]] = None,
        audit_paths: Optional[List[str]] = None,
        exclude_paths: Optional[List[str]] = None
    ):
        super().__init__(app)
        self.enable_price_validation = enable_price_validation
        self.enable_map_protocol = enable_map_protocol
        self.enable_audit_logging = enable_audit_logging
        self.price_validation_paths = price_validation_paths or [
            "/api/v1/optimize",
            "/api/v1/publish",
            "/api/v1/recommendations"
        ]
        self.map_protocol_paths = map_protocol_paths or [
            "/api/v1/models",
            "/api/v1/ai"
        ]
        self.audit_paths = audit_paths or ["/api/v1"]
        self.exclude_paths = exclude_paths or [
            "/health",
            "/metrics",
            "/docs",
            "/openapi.json"
        ]
        self.logger = structlog.get_logger(__name__)

    async def dispatch(self, request: Request, call_next) -> Response:
        """Process the request through guardrails middleware."""
        start_time = datetime.utcnow()
        
        # Skip guardrails for excluded paths
        if any(request.url.path.startswith(path) for path in self.exclude_paths):
            return await call_next(request)

        # Extract tenant and user info
        tenant_id = self._extract_tenant_id(request)
        user_id = self._extract_user_id(request)
        ip_address = self._extract_ip_address(request)
        user_agent = request.headers.get("user-agent")
        session_id = request.headers.get("x-session-id")

        # Initialize guardrails service
        guardrails_service = await get_guardrails_service()

        try:
            # Handle MAP protocol requests
            if (self.enable_map_protocol and 
                any(request.url.path.startswith(path) for path in self.map_protocol_paths)):
                return await self._handle_map_request(
                    request, call_next, guardrails_service, tenant_id, user_id
                )

            # Handle price validation requests
            if (self.enable_price_validation and 
                any(request.url.path.startswith(path) for path in self.price_validation_paths)):
                return await self._handle_price_validation(
                    request, call_next, guardrails_service, tenant_id, user_id,
                    ip_address, user_agent, session_id
                )

            # Handle audit logging for all API requests
            if (self.enable_audit_logging and 
                any(request.url.path.startswith(path) for path in self.audit_paths)):
                return await self._handle_audit_logging(
                    request, call_next, guardrails_service, tenant_id, user_id,
                    ip_address, user_agent, session_id, start_time
                )

            # Default: just call next middleware
            return await call_next(request)

        except Exception as e:
            self.logger.error(
                "Guardrails middleware error",
                error=str(e),
                path=request.url.path,
                tenant_id=tenant_id,
                user_id=user_id
            )
            return await call_next(request)

    async def _handle_map_request(
        self,
        request: Request,
        call_next,
        guardrails_service: GuardrailsService,
        tenant_id: str,
        user_id: str
    ) -> Response:
        """Handle MAP protocol requests."""
        if request.method != "POST":
            return await call_next(request)

        try:
            # Parse request body
            body = await request.json()
            
            # Create MAP request
            map_request = MAPRequest(
                tenant_id=tenant_id,
                user_id=user_id,
                model_type=body.get("model_type", "unknown"),
                operation=body.get("operation", "unknown"),
                parameters=body.get("parameters", {}),
                context=body.get("context", {})
            )

            # Execute MAP request
            map_response = await guardrails_service.execute_map_request(map_request)

            if not map_response.success:
                return JSONResponse(
                    status_code=400,
                    content={
                        "error": "MAP validation failed",
                        "details": map_response.error,
                        "warnings": map_response.warnings
                    }
                )

            # Continue with original request
            response = await call_next(request)
            return response

        except Exception as e:
            self.logger.error(
                "MAP request handling error",
                error=str(e),
                tenant_id=tenant_id,
                user_id=user_id
            )
            return await call_next(request)

    async def _handle_price_validation(
        self,
        request: Request,
        call_next,
        guardrails_service: GuardrailsService,
        tenant_id: str,
        user_id: str,
        ip_address: Optional[str],
        user_agent: Optional[str],
        session_id: Optional[str]
    ) -> Response:
        """Handle price validation requests."""
        if request.method != "POST":
            return await call_next(request)

        try:
            # Parse request body
            body = await request.json()
            
            # Extract price information
            current_price = body.get("current_price")
            new_price = body.get("new_price")
            product_id = body.get("product_id")
            jurisdiction = body.get("jurisdiction", "default")
            context = body.get("context", {})

            if current_price is not None and new_price is not None and product_id:
                # Validate price change
                is_valid, warnings, results = await guardrails_service.validate_price_change(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    product_id=product_id,
                    current_price=Decimal(str(current_price)),
                    new_price=Decimal(str(new_price)),
                    jurisdiction=jurisdiction,
                    context=context,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    session_id=session_id
                )

                if not is_valid:
                    return JSONResponse(
                        status_code=400,
                        content={
                            "error": "Price validation failed",
                            "violations": results,
                            "warnings": warnings
                        }
                    )

                # Add warnings to response headers
                if warnings:
                    request.state.price_warnings = warnings

            # Continue with original request
            response = await call_next(request)
            return response

        except Exception as e:
            self.logger.error(
                "Price validation error",
                error=str(e),
                tenant_id=tenant_id,
                user_id=user_id
            )
            return await call_next(request)

    async def _handle_audit_logging(
        self,
        request: Request,
        call_next,
        guardrails_service: GuardrailsService,
        tenant_id: str,
        user_id: str,
        ip_address: Optional[str],
        user_agent: Optional[str],
        session_id: Optional[str],
        start_time: datetime
    ) -> Response:
        """Handle audit logging for all requests."""
        # Process the request
        response = await call_next(request)
        
        try:
            # Determine event type based on path and method
            event_type = self._determine_event_type(request.url.path, request.method)
            
            # Create audit event
            event = AuditEvent(
                tenant_id=tenant_id,
                user_id=user_id,
                event_type=event_type,
                resource_type="api_endpoint",
                resource_id=request.url.path,
                action=f"{request.method}_{event_type}",
                details={
                    "method": request.method,
                    "path": request.url.path,
                    "query_params": dict(request.query_params),
                    "status_code": response.status_code,
                    "duration_ms": (datetime.utcnow() - start_time).total_seconds() * 1000,
                    "content_length": response.headers.get("content-length", 0)
                },
                ip_address=ip_address,
                user_agent=user_agent,
                session_id=session_id
            )

            # Log the event
            await guardrails_service.audit_logger.log_event(event)

        except Exception as e:
            self.logger.error(
                "Audit logging error",
                error=str(e),
                tenant_id=tenant_id,
                user_id=user_id
            )

        return response

    def _extract_tenant_id(self, request: Request) -> str:
        """Extract tenant ID from request."""
        # Try different sources in order of preference
        tenant_id = (
            request.headers.get("x-tenant-id") or
            request.query_params.get("tenant_id") or
            request.path_params.get("tenant_id") or
            "default"
        )
        return tenant_id

    def _extract_user_id(self, request: Request) -> str:
        """Extract user ID from request."""
        # Try different sources in order of preference
        user_id = (
            request.headers.get("x-user-id") or
            request.query_params.get("user_id") or
            request.path_params.get("user_id") or
            "anonymous"
        )
        return user_id

    def _extract_ip_address(self, request: Request) -> Optional[str]:
        """Extract IP address from request."""
        # Try different headers for IP address
        ip_address = (
            request.headers.get("x-forwarded-for") or
            request.headers.get("x-real-ip") or
            request.client.host if request.client else None
        )
        
        # Handle X-Forwarded-For with multiple IPs
        if ip_address and "," in ip_address:
            ip_address = ip_address.split(",")[0].strip()
            
        return ip_address

    def _determine_event_type(self, path: str, method: str) -> AuditEventType:
        """Determine audit event type based on path and method."""
        path_lower = path.lower()
        
        if "optimize" in path_lower:
            return AuditEventType.MODEL_UPDATE
        elif "publish" in path_lower:
            return AuditEventType.PRICE_CHANGE
        elif "recommendations" in path_lower:
            return AuditEventType.MODEL_UPDATE
        elif "simulation" in path_lower:
            return AuditEventType.MODEL_UPDATE
        elif "reports" in path_lower:
            return AuditEventType.MODEL_UPDATE
        elif "analytics" in path_lower:
            return AuditEventType.MODEL_UPDATE
        elif "models" in path_lower or "ai" in path_lower:
            return AuditEventType.MAP_ACCESS
        else:
            return AuditEventType.MODEL_UPDATE


class PriceValidationMiddleware(BaseHTTPMiddleware):
    """Middleware specifically for price validation."""
    
    def __init__(self, app: ASGIApp, validation_paths: Optional[List[str]] = None):
        super().__init__(app)
        self.validation_paths = validation_paths or [
            "/api/v1/optimize",
            "/api/v1/publish"
        ]
        self.logger = structlog.get_logger(__name__)

    async def dispatch(self, request: Request, call_next) -> Response:
        """Process price validation."""
        if not any(request.url.path.startswith(path) for path in self.validation_paths):
            return await call_next(request)

        if request.method != "POST":
            return await call_next(request)

        try:
            # Get guardrails service
            guardrails_service = await get_guardrails_service()
            
            # Extract info
            tenant_id = request.headers.get("x-tenant-id", "default")
            user_id = request.headers.get("x-user-id", "anonymous")
            
            # Parse body
            body = await request.json()
            
            # Validate price change if present
            if "current_price" in body and "new_price" in body and "product_id" in body:
                is_valid, warnings, results = await guardrails_service.validate_price_change(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    product_id=body["product_id"],
                    current_price=Decimal(str(body["current_price"])),
                    new_price=Decimal(str(body["new_price"])),
                    jurisdiction=body.get("jurisdiction", "default"),
                    context=body.get("context", {})
                )

                if not is_valid:
                    return JSONResponse(
                        status_code=400,
                        content={
                            "error": "Price validation failed",
                            "violations": results,
                            "warnings": warnings
                        }
                    )

        except Exception as e:
            self.logger.error("Price validation middleware error", error=str(e))

        return await call_next(request)


class AuditLoggingMiddleware(BaseHTTPMiddleware):
    """Middleware specifically for audit logging."""
    
    def __init__(self, app: ASGIApp, audit_paths: Optional[List[str]] = None):
        super().__init__(app)
        self.audit_paths = audit_paths or ["/api/v1"]
        self.logger = structlog.get_logger(__name__)

    async def dispatch(self, request: Request, call_next) -> Response:
        """Process audit logging."""
        if not any(request.url.path.startswith(path) for path in self.audit_paths):
            return await call_next(request)

        start_time = datetime.utcnow()
        
        # Process request
        response = await call_next(request)
        
        try:
            # Get guardrails service
            guardrails_service = await get_guardrails_service()
            
            # Extract info
            tenant_id = request.headers.get("x-tenant-id", "default")
            user_id = request.headers.get("x-user-id", "anonymous")
            ip_address = request.headers.get("x-forwarded-for", request.client.host if request.client else None)
            user_agent = request.headers.get("user-agent")
            session_id = request.headers.get("x-session-id")
            
            # Determine event type
            event_type = self._determine_event_type(request.url.path, request.method)
            
            # Create audit event
            event = AuditEvent(
                tenant_id=tenant_id,
                user_id=user_id,
                event_type=event_type,
                resource_type="api_endpoint",
                resource_id=request.url.path,
                action=f"{request.method}_{event_type}",
                details={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": (datetime.utcnow() - start_time).total_seconds() * 1000
                },
                ip_address=ip_address,
                user_agent=user_agent,
                session_id=session_id
            )

            # Log event
            await guardrails_service.audit_logger.log_event(event)

        except Exception as e:
            self.logger.error("Audit logging middleware error", error=str(e))

        return response

    def _determine_event_type(self, path: str, method: str) -> AuditEventType:
        """Determine audit event type."""
        path_lower = path.lower()
        
        if "optimize" in path_lower:
            return AuditEventType.MODEL_UPDATE
        elif "publish" in path_lower:
            return AuditEventType.PRICE_CHANGE
        elif "recommendations" in path_lower:
            return AuditEventType.MODEL_UPDATE
        else:
            return AuditEventType.MODEL_UPDATE
