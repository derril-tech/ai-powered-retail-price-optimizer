"""
Rate limiting middleware for FastAPI using Redis cache.
"""

import time
from typing import Optional, Dict, Any
from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
import logging
from packages.shared.cache import get_cache_service, RateLimiterConfig

logger = logging.getLogger(__name__)


class RateLimitMiddleware:
    """Rate limiting middleware for FastAPI"""
    
    def __init__(self, config: Optional[RateLimiterConfig] = None):
        self.config = config or RateLimiterConfig()
        self._cache_service = None
    
    async def __call__(self, request: Request, call_next):
        """Process request with rate limiting"""
        try:
            # Get tenant ID from request
            tenant_id = self._extract_tenant_id(request)
            if not tenant_id:
                # Skip rate limiting for requests without tenant ID
                return await call_next(request)
            
            # Get cache service
            if not self._cache_service:
                self._cache_service = await get_cache_service()
            
            # Get rate limiter for tenant
            rate_limiter = self._cache_service.get_rate_limiter(tenant_id, self.config)
            
            # Check if request is allowed
            is_allowed = await rate_limiter.is_allowed(tenant_id)
            
            if not is_allowed:
                # Get usage info for error response
                usage = await rate_limiter.get_usage(tenant_id)
                
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={
                        "error": "Rate limit exceeded",
                        "message": f"Too many requests for tenant {tenant_id}",
                        "usage": usage,
                        "retry_after": self.config.window_size
                    },
                    headers={
                        "X-RateLimit-Limit": str(self.config.max_requests),
                        "X-RateLimit-Remaining": str(usage["remaining_requests"]),
                        "X-RateLimit-Reset": str(int(time.time()) + self.config.window_size),
                        "Retry-After": str(self.config.window_size)
                    }
                )
            
            # Add rate limit headers to response
            response = await call_next(request)
            
            # Get current usage for headers
            usage = await rate_limiter.get_usage(tenant_id)
            
            response.headers["X-RateLimit-Limit"] = str(self.config.max_requests)
            response.headers["X-RateLimit-Remaining"] = str(usage["remaining_requests"])
            response.headers["X-RateLimit-Reset"] = str(int(time.time()) + self.config.window_size)
            
            return response
            
        except Exception as e:
            logger.error(f"Rate limiting error: {e}")
            # On error, allow the request to proceed
            return await call_next(request)
    
    def _extract_tenant_id(self, request: Request) -> Optional[str]:
        """Extract tenant ID from request"""
        # Try to get from header first
        tenant_id = request.headers.get("X-Tenant-ID")
        if tenant_id:
            return tenant_id
        
        # Try to get from query parameter
        tenant_id = request.query_params.get("tenant_id")
        if tenant_id:
            return tenant_id
        
        # Try to get from path parameters (for organization-scoped routes)
        if hasattr(request, "path_params") and request.path_params:
            org_id = request.path_params.get("organization_id")
            if org_id:
                return org_id
        
        # Try to get from JWT token (if available)
        # This would require JWT middleware to set tenant_id in request state
        if hasattr(request.state, "tenant_id"):
            return request.state.tenant_id
        
        return None


class PerEndpointRateLimit:
    """Rate limiting decorator for specific endpoints"""
    
    def __init__(self, 
                 max_requests: int = 100,
                 window_size: int = 3600,
                 burst_limit: int = 10,
                 tenant_key: str = "organization_id"):
        self.config = RateLimiterConfig(
            max_requests=max_requests,
            window_size=window_size,
            burst_limit=burst_limit
        )
        self.tenant_key = tenant_key
        self._cache_service = None
    
    async def __call__(self, request: Request, call_next):
        """Process request with endpoint-specific rate limiting"""
        try:
            # Get tenant ID from request
            tenant_id = self._extract_tenant_id(request)
            if not tenant_id:
                # Skip rate limiting for requests without tenant ID
                return await call_next(request)
            
            # Get cache service
            if not self._cache_service:
                self._cache_service = await get_cache_service()
            
            # Create endpoint-specific rate limiter
            endpoint_key = f"{tenant_id}:{request.url.path}"
            rate_limiter = self._cache_service.get_rate_limiter(endpoint_key, self.config)
            
            # Check if request is allowed
            is_allowed = await rate_limiter.is_allowed(endpoint_key)
            
            if not is_allowed:
                # Get usage info for error response
                usage = await rate_limiter.get_usage(endpoint_key)
                
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={
                        "error": "Rate limit exceeded",
                        "message": f"Too many requests for endpoint {request.url.path}",
                        "usage": usage,
                        "retry_after": self.config.window_size
                    },
                    headers={
                        "X-RateLimit-Limit": str(self.config.max_requests),
                        "X-RateLimit-Remaining": str(usage["remaining_requests"]),
                        "X-RateLimit-Reset": str(int(time.time()) + self.config.window_size),
                        "Retry-After": str(self.config.window_size)
                    }
                )
            
            # Add rate limit headers to response
            response = await call_next(request)
            
            # Get current usage for headers
            usage = await rate_limiter.get_usage(endpoint_key)
            
            response.headers["X-RateLimit-Limit"] = str(self.config.max_requests)
            response.headers["X-RateLimit-Remaining"] = str(usage["remaining_requests"])
            response.headers["X-RateLimit-Reset"] = str(int(time.time()) + self.config.window_size)
            
            return response
            
        except Exception as e:
            logger.error(f"Endpoint rate limiting error: {e}")
            # On error, allow the request to proceed
            return await call_next(request)
    
    def _extract_tenant_id(self, request: Request) -> Optional[str]:
        """Extract tenant ID from request"""
        # Try to get from path parameters first
        if hasattr(request, "path_params") and request.path_params:
            tenant_id = request.path_params.get(self.tenant_key)
            if tenant_id:
                return tenant_id
        
        # Try to get from header
        tenant_id = request.headers.get("X-Tenant-ID")
        if tenant_id:
            return tenant_id
        
        # Try to get from query parameter
        tenant_id = request.query_params.get("tenant_id")
        if tenant_id:
            return tenant_id
        
        # Try to get from JWT token (if available)
        if hasattr(request.state, "tenant_id"):
            return request.state.tenant_id
        
        return None


def rate_limit(max_requests: int = 100, 
               window_size: int = 3600, 
               burst_limit: int = 10,
               tenant_key: str = "organization_id"):
    """Decorator for applying rate limiting to specific endpoints"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # This would be used as a dependency injection
            # The actual rate limiting would be handled by middleware
            return await func(*args, **kwargs)
        return wrapper
    return decorator


# Predefined rate limit configurations
RATE_LIMITS = {
    "default": RateLimiterConfig(max_requests=1000, window_size=3600, burst_limit=100),
    "strict": RateLimiterConfig(max_requests=100, window_size=3600, burst_limit=10),
    "optimization": RateLimiterConfig(max_requests=10, window_size=3600, burst_limit=2),
    "publish": RateLimiterConfig(max_requests=50, window_size=3600, burst_limit=5),
    "analytics": RateLimiterConfig(max_requests=200, window_size=3600, burst_limit=20),
    "reports": RateLimiterConfig(max_requests=20, window_size=3600, burst_limit=3),
}
