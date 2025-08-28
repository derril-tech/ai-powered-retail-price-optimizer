"""
Security Middleware for API Protection

This module provides:
- CORS (Cross-Origin Resource Sharing) configuration
- CSRF (Cross-Site Request Forgery) protection
- CSP (Content Security Policy) headers
- Security headers (HSTS, X-Frame-Options, etc.)
- Request sanitization and validation
"""

import asyncio
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urlparse

import structlog
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from packages.shared.cache import get_cache_service


class SecurityConfig:
    """Configuration for security middleware."""
    
    def __init__(
        self,
        # CORS settings
        allowed_origins: Optional[List[str]] = None,
        allowed_methods: Optional[List[str]] = None,
        allowed_headers: Optional[List[str]] = None,
        allow_credentials: bool = True,
        max_age: int = 86400,  # 24 hours
        
        # CSRF settings
        enable_csrf: bool = True,
        csrf_token_header: str = "X-CSRF-Token",
        csrf_cookie_name: str = "csrf_token",
        csrf_token_length: int = 32,
        csrf_token_ttl: int = 3600,  # 1 hour
        
        # CSP settings
        enable_csp: bool = True,
        csp_policy: Optional[str] = None,
        csp_report_only: bool = False,
        
        # Security headers
        enable_security_headers: bool = True,
        hsts_max_age: int = 31536000,  # 1 year
        hsts_include_subdomains: bool = True,
        hsts_preload: bool = False,
        
        # Rate limiting
        enable_rate_limiting: bool = True,
        rate_limit_window: int = 60,  # 1 minute
        rate_limit_max_requests: int = 100,
        
        # Request validation
        enable_request_validation: bool = True,
        max_request_size: int = 10 * 1024 * 1024,  # 10MB
        allowed_content_types: Optional[Set[str]] = None,
        
        # Excluded paths
        excluded_paths: Optional[List[str]] = None
    ):
        # CORS defaults
        self.allowed_origins = allowed_origins or ["http://localhost:3000", "https://localhost:3000"]
        self.allowed_methods = allowed_methods or ["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"]
        self.allowed_headers = allowed_headers or [
            "Content-Type", "Authorization", "X-Requested-With",
            "X-Tenant-ID", "X-User-ID", "X-Session-ID", "X-CSRF-Token"
        ]
        self.allow_credentials = allow_credentials
        self.max_age = max_age
        
        # CSRF defaults
        self.enable_csrf = enable_csrf
        self.csrf_token_header = csrf_token_header
        self.csrf_cookie_name = csrf_cookie_name
        self.csrf_token_length = csrf_token_length
        self.csrf_token_ttl = csrf_token_ttl
        
        # CSP defaults
        self.enable_csp = enable_csp
        self.csp_policy = csp_policy or (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "font-src 'self' data:; "
            "connect-src 'self' ws: wss:; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )
        self.csp_report_only = csp_report_only
        
        # Security headers defaults
        self.enable_security_headers = enable_security_headers
        self.hsts_max_age = hsts_max_age
        self.hsts_include_subdomains = hsts_include_subdomains
        self.hsts_preload = hsts_preload
        
        # Rate limiting defaults
        self.enable_rate_limiting = enable_rate_limiting
        self.rate_limit_window = rate_limit_window
        self.rate_limit_max_requests = rate_limit_max_requests
        
        # Request validation defaults
        self.enable_request_validation = enable_request_validation
        self.max_request_size = max_request_size
        self.allowed_content_types = allowed_content_types or {
            "application/json",
            "application/x-www-form-urlencoded",
            "multipart/form-data",
            "text/plain"
        }
        
        # Excluded paths
        self.excluded_paths = excluded_paths or [
            "/health",
            "/metrics",
            "/docs",
            "/openapi.json",
            "/favicon.ico"
        ]


class SecurityMiddleware(BaseHTTPMiddleware):
    """Comprehensive security middleware."""
    
    def __init__(self, app: ASGIApp, config: Optional[SecurityConfig] = None):
        super().__init__(app)
        self.config = config or SecurityConfig()
        self.logger = structlog.get_logger(__name__)

    async def dispatch(self, request: Request, call_next) -> Response:
        """Process request through security middleware."""
        # Skip security checks for excluded paths
        if any(request.url.path.startswith(path) for path in self.config.excluded_paths):
            return await call_next(request)

        try:
            # Handle CORS preflight requests
            if request.method == "OPTIONS":
                return await self._handle_cors_preflight(request)

            # Validate request size and content type
            if self.config.enable_request_validation:
                validation_error = await self._validate_request(request)
                if validation_error:
                    return validation_error

            # Check rate limiting
            if self.config.enable_rate_limiting:
                rate_limit_error = await self._check_rate_limit(request)
                if rate_limit_error:
                    return rate_limit_error

            # Check CSRF protection
            if self.config.enable_csrf:
                csrf_error = await self._check_csrf(request)
                if csrf_error:
                    return csrf_error

            # Process the request
            response = await call_next(request)

            # Add security headers
            if self.config.enable_security_headers:
                self._add_security_headers(response)

            # Add CORS headers
            self._add_cors_headers(request, response)

            # Add CSP headers
            if self.config.enable_csp:
                self._add_csp_headers(response)

            return response

        except Exception as e:
            self.logger.error(
                "Security middleware error",
                error=str(e),
                path=request.url.path,
                method=request.method
            )
            return await call_next(request)

    async def _handle_cors_preflight(self, request: Request) -> Response:
        """Handle CORS preflight requests."""
        origin = request.headers.get("origin")
        
        if not origin or origin not in self.config.allowed_origins:
            return JSONResponse(
                status_code=403,
                content={"error": "Origin not allowed"}
            )

        response = JSONResponse(content={})
        
        # Add CORS headers
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Methods"] = ", ".join(self.config.allowed_methods)
        response.headers["Access-Control-Allow-Headers"] = ", ".join(self.config.allowed_headers)
        response.headers["Access-Control-Max-Age"] = str(self.config.max_age)
        
        if self.config.allow_credentials:
            response.headers["Access-Control-Allow-Credentials"] = "true"

        return response

    async def _validate_request(self, request: Request) -> Optional[Response]:
        """Validate request size and content type."""
        # Check content type for non-GET requests
        if request.method not in ["GET", "HEAD", "OPTIONS"]:
            content_type = request.headers.get("content-type", "")
            
            # Extract base content type
            if ";" in content_type:
                content_type = content_type.split(";")[0].strip()
            
            if content_type and content_type not in self.config.allowed_content_types:
                return JSONResponse(
                    status_code=415,
                    content={"error": f"Content type '{content_type}' not allowed"}
                )

        # Check request size (for POST/PUT/PATCH)
        if request.method in ["POST", "PUT", "PATCH"]:
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    size = int(content_length)
                    if size > self.config.max_request_size:
                        return JSONResponse(
                            status_code=413,
                            content={"error": "Request too large"}
                        )
                except ValueError:
                    pass

        return None

    async def _check_rate_limit(self, request: Request) -> Optional[Response]:
        """Check rate limiting for the request."""
        try:
            cache_service = get_cache_service()
            if not cache_service:
                return None

            # Extract client identifier
            client_id = self._get_client_id(request)
            
            # Create rate limit key
            window_start = datetime.utcnow().replace(
                second=0, microsecond=0
            ).timestamp()
            key = f"rate_limit:{client_id}:{int(window_start)}"

            # Check current count
            current_count = await cache_service.redis_client.get(key)
            count = int(current_count) if current_count else 0

            if count >= self.config.rate_limit_max_requests:
                return JSONResponse(
                    status_code=429,
                    content={"error": "Rate limit exceeded"}
                )

            # Increment counter
            await cache_service.redis_client.incr(key)
            await cache_service.redis_client.expire(key, self.config.rate_limit_window)

        except Exception as e:
            self.logger.error("Rate limiting error", error=str(e))

        return None

    async def _check_csrf(self, request: Request) -> Optional[Response]:
        """Check CSRF protection for state-changing requests."""
        if request.method not in ["POST", "PUT", "DELETE", "PATCH"]:
            return None

        try:
            # Get CSRF token from header
            csrf_token = request.headers.get(self.config.csrf_token_header)
            if not csrf_token:
                return JSONResponse(
                    status_code=403,
                    content={"error": "CSRF token missing"}
                )

            # Get stored token from cookie
            stored_token = request.cookies.get(self.config.csrf_cookie_name)
            if not stored_token:
                return JSONResponse(
                    status_code=403,
                    content={"error": "CSRF token not found in cookies"}
                )

            # Compare tokens
            if not hmac.compare_digest(csrf_token, stored_token):
                return JSONResponse(
                    status_code=403,
                    content={"error": "CSRF token mismatch"}
                )

        except Exception as e:
            self.logger.error("CSRF check error", error=str(e))
            return JSONResponse(
                status_code=403,
                content={"error": "CSRF validation failed"}
            )

        return None

    def _add_security_headers(self, response: Response):
        """Add security headers to response."""
        # HSTS (HTTP Strict Transport Security)
        hsts_parts = [f"max-age={self.config.hsts_max_age}"]
        if self.config.hsts_include_subdomains:
            hsts_parts.append("includeSubDomains")
        if self.config.hsts_preload:
            hsts_parts.append("preload")
        response.headers["Strict-Transport-Security"] = "; ".join(hsts_parts)

        # X-Frame-Options
        response.headers["X-Frame-Options"] = "DENY"

        # X-Content-Type-Options
        response.headers["X-Content-Type-Options"] = "nosniff"

        # X-XSS-Protection
        response.headers["X-XSS-Protection"] = "1; mode=block"

        # Referrer-Policy
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Permissions-Policy
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), "
            "payment=(), usb=(), magnetometer=(), gyroscope=()"
        )

    def _add_cors_headers(self, request: Request, response: Response):
        """Add CORS headers to response."""
        origin = request.headers.get("origin")
        
        if origin and origin in self.config.allowed_origins:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Expose-Headers"] = "Content-Length, X-Total-Count"

    def _add_csp_headers(self, response: Response):
        """Add Content Security Policy headers."""
        header_name = "Content-Security-Policy-Report-Only" if self.config.csp_report_only else "Content-Security-Policy"
        response.headers[header_name] = self.config.csp_policy

    def _get_client_id(self, request: Request) -> str:
        """Get client identifier for rate limiting."""
        # Try to get from X-Forwarded-For header first
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            # Take the first IP in the chain
            client_ip = forwarded_for.split(",")[0].strip()
        else:
            client_ip = request.client.host if request.client else "unknown"

        # Add user ID if available for more granular rate limiting
        user_id = request.headers.get("x-user-id", "anonymous")
        
        return f"{client_ip}:{user_id}"


class CSRFMiddleware(BaseHTTPMiddleware):
    """Middleware specifically for CSRF protection."""
    
    def __init__(self, app: ASGIApp, config: Optional[SecurityConfig] = None):
        super().__init__(app)
        self.config = config or SecurityConfig()
        self.logger = structlog.get_logger(__name__)

    async def dispatch(self, request: Request, call_next) -> Response:
        """Process CSRF protection."""
        if not self.config.enable_csrf:
            return await call_next(request)

        # Skip CSRF for excluded paths
        if any(request.url.path.startswith(path) for path in self.config.excluded_paths):
            return await call_next(request)

        # Skip CSRF for GET/HEAD/OPTIONS requests
        if request.method in ["GET", "HEAD", "OPTIONS"]:
            response = await call_next(request)
            
            # Generate and set CSRF token for GET requests
            if request.method == "GET":
                await self._set_csrf_token(response)
            
            return response

        # Check CSRF for state-changing requests
        csrf_error = await self._check_csrf(request)
        if csrf_error:
            return csrf_error

        response = await call_next(request)
        return response

    async def _set_csrf_token(self, response: Response):
        """Set CSRF token in cookie."""
        try:
            # Generate new CSRF token
            token = secrets.token_urlsafe(self.config.csrf_token_length)
            
            # Set cookie
            response.set_cookie(
                key=self.config.csrf_cookie_name,
                value=token,
                max_age=self.config.csrf_token_ttl,
                httponly=True,
                secure=True,  # Only send over HTTPS
                samesite="strict"
            )

        except Exception as e:
            self.logger.error("Failed to set CSRF token", error=str(e))

    async def _check_csrf(self, request: Request) -> Optional[Response]:
        """Check CSRF token validity."""
        try:
            # Get CSRF token from header
            csrf_token = request.headers.get(self.config.csrf_token_header)
            if not csrf_token:
                return JSONResponse(
                    status_code=403,
                    content={"error": "CSRF token missing"}
                )

            # Get stored token from cookie
            stored_token = request.cookies.get(self.config.csrf_cookie_name)
            if not stored_token:
                return JSONResponse(
                    status_code=403,
                    content={"error": "CSRF token not found in cookies"}
                )

            # Compare tokens using constant-time comparison
            if not hmac.compare_digest(csrf_token, stored_token):
                return JSONResponse(
                    status_code=403,
                    content={"error": "CSRF token mismatch"}
                )

        except Exception as e:
            self.logger.error("CSRF check error", error=str(e))
            return JSONResponse(
                status_code=403,
                content={"error": "CSRF validation failed"}
            )

        return None


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Middleware specifically for rate limiting."""
    
    def __init__(self, app: ASGIApp, config: Optional[SecurityConfig] = None):
        super().__init__(app)
        self.config = config or SecurityConfig()
        self.logger = structlog.get_logger(__name__)

    async def dispatch(self, request: Request, call_next) -> Response:
        """Process rate limiting."""
        if not self.config.enable_rate_limiting:
            return await call_next(request)

        # Skip rate limiting for excluded paths
        if any(request.url.path.startswith(path) for path in self.config.excluded_paths):
            return await call_next(request)

        # Check rate limit
        rate_limit_error = await self._check_rate_limit(request)
        if rate_limit_error:
            return rate_limit_error

        response = await call_next(request)
        return response

    async def _check_rate_limit(self, request: Request) -> Optional[Response]:
        """Check rate limiting for the request."""
        try:
            cache_service = get_cache_service()
            if not cache_service:
                return None

            # Extract client identifier
            client_id = self._get_client_id(request)
            
            # Create rate limit key
            window_start = datetime.utcnow().replace(
                second=0, microsecond=0
            ).timestamp()
            key = f"rate_limit:{client_id}:{int(window_start)}"

            # Check current count
            current_count = await cache_service.redis_client.get(key)
            count = int(current_count) if current_count else 0

            if count >= self.config.rate_limit_max_requests:
                return JSONResponse(
                    status_code=429,
                    content={
                        "error": "Rate limit exceeded",
                        "retry_after": self.config.rate_limit_window
                    },
                    headers={"Retry-After": str(self.config.rate_limit_window)}
                )

            # Increment counter
            await cache_service.redis_client.incr(key)
            await cache_service.redis_client.expire(key, self.config.rate_limit_window)

            # Add rate limit headers
            remaining = self.config.rate_limit_max_requests - count - 1
            reset_time = int(window_start) + self.config.rate_limit_window

        except Exception as e:
            self.logger.error("Rate limiting error", error=str(e))

        return None

    def _get_client_id(self, request: Request) -> str:
        """Get client identifier for rate limiting."""
        # Try to get from X-Forwarded-For header first
        forwarded_for = request.headers.get("x-forwarded-for")
        if forwarded_for:
            # Take the first IP in the chain
            client_ip = forwarded_for.split(",")[0].strip()
        else:
            client_ip = request.client.host if request.client else "unknown"

        # Add user ID if available for more granular rate limiting
        user_id = request.headers.get("x-user-id", "anonymous")
        
        return f"{client_ip}:{user_id}"


class RequestValidationMiddleware(BaseHTTPMiddleware):
    """Middleware for request validation and sanitization."""
    
    def __init__(self, app: ASGIApp, config: Optional[SecurityConfig] = None):
        super().__init__(app)
        self.config = config or SecurityConfig()
        self.logger = structlog.get_logger(__name__)

    async def dispatch(self, request: Request, call_next) -> Response:
        """Process request validation."""
        if not self.config.enable_request_validation:
            return await call_next(request)

        # Skip validation for excluded paths
        if any(request.url.path.startswith(path) for path in self.config.excluded_paths):
            return await call_next(request)

        # Validate request
        validation_error = await self._validate_request(request)
        if validation_error:
            return validation_error

        response = await call_next(request)
        return response

    async def _validate_request(self, request: Request) -> Optional[Response]:
        """Validate request size, content type, and other properties."""
        # Check content type for non-GET requests
        if request.method not in ["GET", "HEAD", "OPTIONS"]:
            content_type = request.headers.get("content-type", "")
            
            # Extract base content type
            if ";" in content_type:
                content_type = content_type.split(";")[0].strip()
            
            if content_type and content_type not in self.config.allowed_content_types:
                return JSONResponse(
                    status_code=415,
                    content={"error": f"Content type '{content_type}' not allowed"}
                )

        # Check request size (for POST/PUT/PATCH)
        if request.method in ["POST", "PUT", "PATCH"]:
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    size = int(content_length)
                    if size > self.config.max_request_size:
                        return JSONResponse(
                            status_code=413,
                            content={"error": "Request too large"}
                        )
                except ValueError:
                    pass

        # Validate URL length
        if len(str(request.url)) > 2048:  # Reasonable URL length limit
            return JSONResponse(
                status_code=414,
                content={"error": "URL too long"}
            )

        # Check for suspicious headers
        suspicious_headers = [
            "x-forwarded-host",
            "x-forwarded-proto",
            "x-forwarded-port"
        ]
        
        for header in suspicious_headers:
            if header in request.headers:
                # Log suspicious header but don't block
                self.logger.warning(
                    "Suspicious header detected",
                    header=header,
                    value=request.headers[header],
                    client_ip=request.client.host if request.client else "unknown"
                )

        return None
