"""
Redis cache service for the AI-Powered Retail Price Optimizer.

Provides caching for:
- Authentication tokens
- Last recommendations per organization
- Feature dictionaries for ML models
- Per-tenant rate limiters
"""

import json
import time
from typing import Any, Dict, List, Optional, Union
from datetime import datetime, timedelta
import redis.asyncio as redis
from pydantic import BaseModel, Field
import logging

logger = logging.getLogger(__name__)


class CacheConfig(BaseModel):
    """Configuration for Redis cache"""
    redis_url: str = Field(default="redis://localhost:6379")
    default_ttl: int = Field(default=3600, description="Default TTL in seconds")
    max_connections: int = Field(default=10, description="Maximum Redis connections")
    retry_attempts: int = Field(default=3, description="Retry attempts for Redis operations")
    retry_delay: float = Field(default=0.1, description="Delay between retries in seconds")


class RateLimiterConfig(BaseModel):
    """Configuration for rate limiting"""
    window_size: int = Field(default=3600, description="Rate limit window in seconds")
    max_requests: int = Field(default=1000, description="Maximum requests per window")
    burst_limit: int = Field(default=100, description="Burst limit for short periods")


class TokenCache:
    """Cache for authentication tokens"""
    
    def __init__(self, redis_client: redis.Redis, ttl: int = 3600):
        self.redis = redis_client
        self.ttl = ttl
        self.prefix = "token:"
    
    async def store_token(self, user_id: str, token: str, expires_at: datetime) -> bool:
        """Store authentication token"""
        try:
            key = f"{self.prefix}{user_id}"
            data = {
                "token": token,
                "expires_at": expires_at.isoformat(),
                "created_at": datetime.utcnow().isoformat()
            }
            
            # Calculate TTL based on expiration
            ttl_seconds = int((expires_at - datetime.utcnow()).total_seconds())
            if ttl_seconds > 0:
                await self.redis.setex(key, ttl_seconds, json.dumps(data))
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to store token for user {user_id}: {e}")
            return False
    
    async def get_token(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get authentication token"""
        try:
            key = f"{self.prefix}{user_id}"
            data = await self.redis.get(key)
            if data:
                token_data = json.loads(data)
                # Check if token is still valid
                expires_at = datetime.fromisoformat(token_data["expires_at"])
                if expires_at > datetime.utcnow():
                    return token_data
                else:
                    # Token expired, remove it
                    await self.redis.delete(key)
            return None
        except Exception as e:
            logger.error(f"Failed to get token for user {user_id}: {e}")
            return None
    
    async def invalidate_token(self, user_id: str) -> bool:
        """Invalidate authentication token"""
        try:
            key = f"{self.prefix}{user_id}"
            return bool(await self.redis.delete(key))
        except Exception as e:
            logger.error(f"Failed to invalidate token for user {user_id}: {e}")
            return False


class RecommendationCache:
    """Cache for last recommendations per organization"""
    
    def __init__(self, redis_client: redis.Redis, ttl: int = 86400):  # 24 hours
        self.redis = redis_client
        self.ttl = ttl
        self.prefix = "last_rec:"
    
    async def store_last_recommendations(self, organization_id: str, recommendations: List[Dict[str, Any]]) -> bool:
        """Store last recommendations for organization"""
        try:
            key = f"{self.prefix}{organization_id}"
            data = {
                "recommendations": recommendations,
                "created_at": datetime.utcnow().isoformat(),
                "count": len(recommendations)
            }
            await self.redis.setex(key, self.ttl, json.dumps(data))
            return True
        except Exception as e:
            logger.error(f"Failed to store last recommendations for org {organization_id}: {e}")
            return False
    
    async def get_last_recommendations(self, organization_id: str) -> Optional[Dict[str, Any]]:
        """Get last recommendations for organization"""
        try:
            key = f"{self.prefix}{organization_id}"
            data = await self.redis.get(key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"Failed to get last recommendations for org {organization_id}: {e}")
            return None
    
    async def invalidate_recommendations(self, organization_id: str) -> bool:
        """Invalidate last recommendations for organization"""
        try:
            key = f"{self.prefix}{organization_id}"
            return bool(await self.redis.delete(key))
        except Exception as e:
            logger.error(f"Failed to invalidate recommendations for org {organization_id}: {e}")
            return False


class FeatureCache:
    """Cache for feature dictionaries used in ML models"""
    
    def __init__(self, redis_client: redis.Redis, ttl: int = 7200):  # 2 hours
        self.redis = redis_client
        self.ttl = ttl
        self.prefix = "features:"
    
    async def store_feature_dict(self, organization_id: str, model_type: str, features: Dict[str, Any]) -> bool:
        """Store feature dictionary for organization and model type"""
        try:
            key = f"{self.prefix}{organization_id}:{model_type}"
            data = {
                "features": features,
                "created_at": datetime.utcnow().isoformat(),
                "model_type": model_type,
                "feature_count": len(features)
            }
            await self.redis.setex(key, self.ttl, json.dumps(data))
            return True
        except Exception as e:
            logger.error(f"Failed to store features for org {organization_id}, model {model_type}: {e}")
            return False
    
    async def get_feature_dict(self, organization_id: str, model_type: str) -> Optional[Dict[str, Any]]:
        """Get feature dictionary for organization and model type"""
        try:
            key = f"{self.prefix}{organization_id}:{model_type}"
            data = await self.redis.get(key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"Failed to get features for org {organization_id}, model {model_type}: {e}")
            return None
    
    async def invalidate_features(self, organization_id: str, model_type: Optional[str] = None) -> bool:
        """Invalidate feature dictionaries for organization"""
        try:
            if model_type:
                key = f"{self.prefix}{organization_id}:{model_type}"
                return bool(await self.redis.delete(key))
            else:
                # Invalidate all features for organization
                pattern = f"{self.prefix}{organization_id}:*"
                keys = await self.redis.keys(pattern)
                if keys:
                    return bool(await self.redis.delete(*keys))
                return True
        except Exception as e:
            logger.error(f"Failed to invalidate features for org {organization_id}: {e}")
            return False


class RateLimiter:
    """Per-tenant rate limiter using sliding window"""
    
    def __init__(self, redis_client: redis.Redis, config: RateLimiterConfig):
        self.redis = redis_client
        self.config = config
        self.prefix = "rate_limit:"
    
    async def is_allowed(self, tenant_id: str, request_id: Optional[str] = None) -> bool:
        """Check if request is allowed for tenant"""
        try:
            key = f"{self.prefix}{tenant_id}"
            now = int(time.time())
            window_start = now - self.config.window_size
            
            # Add current request timestamp
            await self.redis.zadd(key, {str(now): now})
            
            # Remove old entries outside the window
            await self.redis.zremrangebyscore(key, 0, window_start)
            
            # Count requests in current window
            request_count = await self.redis.zcard(key)
            
            # Set expiry on the key
            await self.redis.expire(key, self.config.window_size)
            
            # Check if within limits
            if request_count <= self.config.max_requests:
                return True
            
            # Check burst limit for short periods
            recent_count = await self.redis.zcount(key, now - 60, now)  # Last minute
            if recent_count <= self.config.burst_limit:
                return True
            
            return False
        except Exception as e:
            logger.error(f"Failed to check rate limit for tenant {tenant_id}: {e}")
            # Allow request on error to prevent blocking
            return True
    
    async def get_usage(self, tenant_id: str) -> Dict[str, Any]:
        """Get current usage statistics for tenant"""
        try:
            key = f"{self.prefix}{tenant_id}"
            now = int(time.time())
            window_start = now - self.config.window_size
            
            # Get total requests in window
            total_requests = await self.redis.zcard(key)
            
            # Get recent requests (last minute)
            recent_requests = await self.redis.zcount(key, now - 60, now)
            
            # Get remaining requests
            remaining = max(0, self.config.max_requests - total_requests)
            
            return {
                "total_requests": total_requests,
                "recent_requests": recent_requests,
                "remaining_requests": remaining,
                "max_requests": self.config.max_requests,
                "burst_limit": self.config.burst_limit,
                "window_size": self.config.window_size
            }
        except Exception as e:
            logger.error(f"Failed to get usage for tenant {tenant_id}: {e}")
            return {
                "total_requests": 0,
                "recent_requests": 0,
                "remaining_requests": self.config.max_requests,
                "max_requests": self.config.max_requests,
                "burst_limit": self.config.burst_limit,
                "window_size": self.config.window_size
            }


class CacheService:
    """Main cache service that manages all cache components"""
    
    def __init__(self, config: CacheConfig):
        self.config = config
        self.redis_client: Optional[redis.Redis] = None
        self.token_cache: Optional[TokenCache] = None
        self.recommendation_cache: Optional[RecommendationCache] = None
        self.feature_cache: Optional[FeatureCache] = None
        self.rate_limiters: Dict[str, RateLimiter] = {}
    
    async def connect(self) -> bool:
        """Connect to Redis"""
        try:
            self.redis_client = redis.from_url(
                self.config.redis_url,
                max_connections=self.config.max_connections,
                decode_responses=True
            )
            
            # Test connection
            await self.redis_client.ping()
            
            # Initialize cache components
            self.token_cache = TokenCache(self.redis_client)
            self.recommendation_cache = RecommendationCache(self.redis_client)
            self.feature_cache = FeatureCache(self.redis_client)
            
            logger.info("Successfully connected to Redis cache")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            return False
    
    async def disconnect(self):
        """Disconnect from Redis"""
        if self.redis_client:
            await self.redis_client.close()
            logger.info("Disconnected from Redis cache")
    
    def get_rate_limiter(self, tenant_id: str, config: Optional[RateLimiterConfig] = None) -> RateLimiter:
        """Get or create rate limiter for tenant"""
        if tenant_id not in self.rate_limiters:
            if config is None:
                config = RateLimiterConfig()
            self.rate_limiters[tenant_id] = RateLimiter(self.redis_client, config)
        return self.rate_limiters[tenant_id]
    
    async def health_check(self) -> Dict[str, Any]:
        """Perform health check on cache service"""
        try:
            if not self.redis_client:
                return {"status": "disconnected", "error": "Redis client not initialized"}
            
            # Test Redis connection
            await self.redis_client.ping()
            
            # Test basic operations
            test_key = "health_check_test"
            await self.redis_client.setex(test_key, 10, "test_value")
            value = await self.redis_client.get(test_key)
            await self.redis_client.delete(test_key)
            
            if value != "test_value":
                return {"status": "error", "error": "Redis read/write test failed"}
            
            return {
                "status": "healthy",
                "redis_connected": True,
                "components": {
                    "token_cache": self.token_cache is not None,
                    "recommendation_cache": self.recommendation_cache is not None,
                    "feature_cache": self.feature_cache is not None,
                    "rate_limiters": len(self.rate_limiters)
                }
            }
        except Exception as e:
            return {"status": "error", "error": str(e)}
    
    async def clear_all(self, organization_id: Optional[str] = None) -> bool:
        """Clear all cache data, optionally for a specific organization"""
        try:
            if organization_id:
                # Clear organization-specific data
                patterns = [
                    f"token:*",  # Tokens are user-specific, not org-specific
                    f"last_rec:{organization_id}",
                    f"features:{organization_id}:*",
                    f"rate_limit:{organization_id}"
                ]
            else:
                # Clear all data
                patterns = ["token:*", "last_rec:*", "features:*", "rate_limit:*"]
            
            total_deleted = 0
            for pattern in patterns:
                keys = await self.redis_client.keys(pattern)
                if keys:
                    deleted = await self.redis_client.delete(*keys)
                    total_deleted += deleted
            
            logger.info(f"Cleared {total_deleted} cache entries")
            return True
        except Exception as e:
            logger.error(f"Failed to clear cache: {e}")
            return False


# Global cache service instance
_cache_service: Optional[CacheService] = None


async def get_cache_service(config: Optional[CacheConfig] = None) -> CacheService:
    """Get or create global cache service instance"""
    global _cache_service
    
    if _cache_service is None:
        if config is None:
            config = CacheConfig()
        _cache_service = CacheService(config)
        await _cache_service.connect()
    
    return _cache_service


async def close_cache_service():
    """Close global cache service"""
    global _cache_service
    
    if _cache_service:
        await _cache_service.disconnect()
        _cache_service = None
