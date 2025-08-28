"""
Cache management API endpoints.
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel
import logging
from packages.shared.cache import get_cache_service, close_cache_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/cache", tags=["cache"])


class CacheHealthResponse(BaseModel):
    """Cache health check response"""
    status: str
    redis_connected: bool
    components: Dict[str, bool]
    error: Optional[str] = None


class CacheClearRequest(BaseModel):
    """Request to clear cache data"""
    organization_id: Optional[str] = None
    cache_type: Optional[str] = None  # "tokens", "recommendations", "features", "rate_limits", "all"


class CacheClearResponse(BaseModel):
    """Response for cache clear operation"""
    success: bool
    message: str
    entries_cleared: Optional[int] = None


class RateLimitUsageResponse(BaseModel):
    """Rate limit usage statistics"""
    tenant_id: str
    total_requests: int
    recent_requests: int
    remaining_requests: int
    max_requests: int
    burst_limit: int
    window_size: int


@router.get("/health", response_model=CacheHealthResponse)
async def get_cache_health():
    """Get cache service health status"""
    try:
        cache_service = await get_cache_service()
        health = await cache_service.health_check()
        return CacheHealthResponse(**health)
    except Exception as e:
        logger.error(f"Cache health check failed: {e}")
        return CacheHealthResponse(
            status="error",
            redis_connected=False,
            components={},
            error=str(e)
        )


@router.post("/clear", response_model=CacheClearResponse)
async def clear_cache(request: CacheClearRequest):
    """Clear cache data"""
    try:
        cache_service = await get_cache_service()
        
        if request.organization_id:
            # Clear organization-specific data
            success = await cache_service.clear_all(request.organization_id)
            message = f"Cleared cache for organization {request.organization_id}"
        else:
            # Clear all cache data
            success = await cache_service.clear_all()
            message = "Cleared all cache data"
        
        if success:
            return CacheClearResponse(
                success=True,
                message=message
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to clear cache"
            )
    except Exception as e:
        logger.error(f"Cache clear failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Cache clear failed: {str(e)}"
        )


@router.get("/rate-limit/{tenant_id}/usage", response_model=RateLimitUsageResponse)
async def get_rate_limit_usage(tenant_id: str):
    """Get rate limit usage for a tenant"""
    try:
        cache_service = await get_cache_service()
        rate_limiter = cache_service.get_rate_limiter(tenant_id)
        usage = await rate_limiter.get_usage(tenant_id)
        
        return RateLimitUsageResponse(
            tenant_id=tenant_id,
            **usage
        )
    except Exception as e:
        logger.error(f"Failed to get rate limit usage for tenant {tenant_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get rate limit usage: {str(e)}"
        )


@router.delete("/rate-limit/{tenant_id}")
async def reset_rate_limit(tenant_id: str):
    """Reset rate limit for a tenant"""
    try:
        cache_service = await get_cache_service()
        
        # Clear rate limit data for tenant
        key = f"rate_limit:{tenant_id}"
        deleted = await cache_service.redis_client.delete(key)
        
        return {
            "success": True,
            "message": f"Reset rate limit for tenant {tenant_id}",
            "entries_cleared": deleted
        }
    except Exception as e:
        logger.error(f"Failed to reset rate limit for tenant {tenant_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reset rate limit: {str(e)}"
        )


@router.get("/stats")
async def get_cache_stats():
    """Get cache statistics"""
    try:
        cache_service = await get_cache_service()
        
        # Get Redis info
        info = await cache_service.redis_client.info()
        
        # Get key counts for different cache types
        token_keys = await cache_service.redis_client.keys("token:*")
        rec_keys = await cache_service.redis_client.keys("last_rec:*")
        feature_keys = await cache_service.redis_client.keys("features:*")
        rate_limit_keys = await cache_service.redis_client.keys("rate_limit:*")
        
        return {
            "redis_info": {
                "version": info.get("redis_version"),
                "used_memory": info.get("used_memory_human"),
                "connected_clients": info.get("connected_clients"),
                "total_commands_processed": info.get("total_commands_processed"),
                "keyspace_hits": info.get("keyspace_hits"),
                "keyspace_misses": info.get("keyspace_misses"),
            },
            "cache_counts": {
                "tokens": len(token_keys),
                "recommendations": len(rec_keys),
                "features": len(feature_keys),
                "rate_limits": len(rate_limit_keys),
                "total": len(token_keys) + len(rec_keys) + len(feature_keys) + len(rate_limit_keys)
            },
            "rate_limiters": len(cache_service.rate_limiters)
        }
    except Exception as e:
        logger.error(f"Failed to get cache stats: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get cache stats: {str(e)}"
        )


@router.post("/reconnect")
async def reconnect_cache():
    """Reconnect to Redis cache"""
    try:
        # Close existing connection
        await close_cache_service()
        
        # Get new connection
        cache_service = await get_cache_service()
        
        # Test connection
        health = await cache_service.health_check()
        
        if health["status"] == "healthy":
            return {
                "success": True,
                "message": "Successfully reconnected to Redis cache"
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to reconnect to Redis cache"
            )
    except Exception as e:
        logger.error(f"Cache reconnect failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Cache reconnect failed: {str(e)}"
        )
