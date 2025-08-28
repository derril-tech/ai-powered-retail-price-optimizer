"""
Unit tests for Redis cache service.
"""

import pytest
import asyncio
import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from packages.shared.cache import (
    CacheConfig,
    RateLimiterConfig,
    TokenCache,
    RecommendationCache,
    FeatureCache,
    RateLimiter,
    CacheService,
    get_cache_service,
    close_cache_service
)


@pytest.fixture
def mock_redis_client():
    """Mock Redis client"""
    client = AsyncMock()
    client.ping = AsyncMock(return_value=True)
    client.setex = AsyncMock(return_value=True)
    client.get = AsyncMock(return_value=None)
    client.delete = AsyncMock(return_value=1)
    client.zadd = AsyncMock(return_value=1)
    client.zremrangebyscore = AsyncMock(return_value=0)
    client.zcard = AsyncMock(return_value=0)
    client.zcount = AsyncMock(return_value=0)
    client.expire = AsyncMock(return_value=True)
    client.keys = AsyncMock(return_value=[])
    client.info = AsyncMock(return_value={
        "redis_version": "7.0.0",
        "used_memory_human": "1.0M",
        "connected_clients": 1,
        "total_commands_processed": 100,
        "keyspace_hits": 50,
        "keyspace_misses": 10
    })
    return client


@pytest.fixture
def cache_config():
    """Cache configuration for testing"""
    return CacheConfig(
        redis_url="redis://localhost:6379",
        default_ttl=3600,
        max_connections=5,
        retry_attempts=2,
        retry_delay=0.1
    )


@pytest.fixture
def rate_limiter_config():
    """Rate limiter configuration for testing"""
    return RateLimiterConfig(
        window_size=3600,
        max_requests=100,
        burst_limit=10
    )


class TestTokenCache:
    """Test TokenCache class"""
    
    @pytest.mark.asyncio
    async def test_store_token(self, mock_redis_client):
        """Test storing authentication token"""
        cache = TokenCache(mock_redis_client)
        expires_at = datetime.utcnow() + timedelta(hours=1)
        
        result = await cache.store_token("user123", "token123", expires_at)
        
        assert result is True
        mock_redis_client.setex.assert_called_once()
        
        # Verify the stored data
        call_args = mock_redis_client.setex.call_args
        assert call_args[0][0] == "token:user123"
        stored_data = json.loads(call_args[0][1])
        assert stored_data["token"] == "token123"
        assert stored_data["expires_at"] == expires_at.isoformat()
    
    @pytest.mark.asyncio
    async def test_get_token_valid(self, mock_redis_client):
        """Test getting valid token"""
        cache = TokenCache(mock_redis_client)
        expires_at = datetime.utcnow() + timedelta(hours=1)
        
        token_data = {
            "token": "token123",
            "expires_at": expires_at.isoformat(),
            "created_at": datetime.utcnow().isoformat()
        }
        mock_redis_client.get.return_value = json.dumps(token_data)
        
        result = await cache.get_token("user123")
        
        assert result is not None
        assert result["token"] == "token123"
        mock_redis_client.get.assert_called_once_with("token:user123")
    
    @pytest.mark.asyncio
    async def test_get_token_expired(self, mock_redis_client):
        """Test getting expired token"""
        cache = TokenCache(mock_redis_client)
        expires_at = datetime.utcnow() - timedelta(hours=1)  # Expired
        
        token_data = {
            "token": "token123",
            "expires_at": expires_at.isoformat(),
            "created_at": datetime.utcnow().isoformat()
        }
        mock_redis_client.get.return_value = json.dumps(token_data)
        
        result = await cache.get_token("user123")
        
        assert result is None
        mock_redis_client.delete.assert_called_once_with("token:user123")
    
    @pytest.mark.asyncio
    async def test_invalidate_token(self, mock_redis_client):
        """Test invalidating token"""
        cache = TokenCache(mock_redis_client)
        
        result = await cache.invalidate_token("user123")
        
        assert result is True
        mock_redis_client.delete.assert_called_once_with("token:user123")


class TestRecommendationCache:
    """Test RecommendationCache class"""
    
    @pytest.mark.asyncio
    async def test_store_last_recommendations(self, mock_redis_client):
        """Test storing last recommendations"""
        cache = RecommendationCache(mock_redis_client)
        recommendations = [
            {"product_id": "prod1", "price": 10.0},
            {"product_id": "prod2", "price": 20.0}
        ]
        
        result = await cache.store_last_recommendations("org123", recommendations)
        
        assert result is True
        mock_redis_client.setex.assert_called_once()
        
        # Verify the stored data
        call_args = mock_redis_client.setex.call_args
        assert call_args[0][0] == "last_rec:org123"
        stored_data = json.loads(call_args[0][1])
        assert stored_data["recommendations"] == recommendations
        assert stored_data["count"] == 2
    
    @pytest.mark.asyncio
    async def test_get_last_recommendations(self, mock_redis_client):
        """Test getting last recommendations"""
        cache = RecommendationCache(mock_redis_client)
        recommendations = [
            {"product_id": "prod1", "price": 10.0},
            {"product_id": "prod2", "price": 20.0}
        ]
        
        data = {
            "recommendations": recommendations,
            "created_at": datetime.utcnow().isoformat(),
            "count": 2
        }
        mock_redis_client.get.return_value = json.dumps(data)
        
        result = await cache.get_last_recommendations("org123")
        
        assert result is not None
        assert result["recommendations"] == recommendations
        assert result["count"] == 2
        mock_redis_client.get.assert_called_once_with("last_rec:org123")
    
    @pytest.mark.asyncio
    async def test_invalidate_recommendations(self, mock_redis_client):
        """Test invalidating recommendations"""
        cache = RecommendationCache(mock_redis_client)
        
        result = await cache.invalidate_recommendations("org123")
        
        assert result is True
        mock_redis_client.delete.assert_called_once_with("last_rec:org123")


class TestFeatureCache:
    """Test FeatureCache class"""
    
    @pytest.mark.asyncio
    async def test_store_feature_dict(self, mock_redis_client):
        """Test storing feature dictionary"""
        cache = FeatureCache(mock_redis_client)
        features = {
            "price": [10.0, 20.0, 30.0],
            "demand": [100, 200, 300],
            "elasticity": [-1.5, -2.0, -1.8]
        }
        
        result = await cache.store_feature_dict("org123", "elasticity", features)
        
        assert result is True
        mock_redis_client.setex.assert_called_once()
        
        # Verify the stored data
        call_args = mock_redis_client.setex.call_args
        assert call_args[0][0] == "features:org123:elasticity"
        stored_data = json.loads(call_args[0][1])
        assert stored_data["features"] == features
        assert stored_data["model_type"] == "elasticity"
        assert stored_data["feature_count"] == 3
    
    @pytest.mark.asyncio
    async def test_get_feature_dict(self, mock_redis_client):
        """Test getting feature dictionary"""
        cache = FeatureCache(mock_redis_client)
        features = {
            "price": [10.0, 20.0, 30.0],
            "demand": [100, 200, 300]
        }
        
        data = {
            "features": features,
            "created_at": datetime.utcnow().isoformat(),
            "model_type": "elasticity",
            "feature_count": 2
        }
        mock_redis_client.get.return_value = json.dumps(data)
        
        result = await cache.get_feature_dict("org123", "elasticity")
        
        assert result is not None
        assert result["features"] == features
        assert result["model_type"] == "elasticity"
        mock_redis_client.get.assert_called_once_with("features:org123:elasticity")
    
    @pytest.mark.asyncio
    async def test_invalidate_features_specific(self, mock_redis_client):
        """Test invalidating specific features"""
        cache = FeatureCache(mock_redis_client)
        
        result = await cache.invalidate_features("org123", "elasticity")
        
        assert result is True
        mock_redis_client.delete.assert_called_once_with("features:org123:elasticity")
    
    @pytest.mark.asyncio
    async def test_invalidate_features_all(self, mock_redis_client):
        """Test invalidating all features for organization"""
        cache = FeatureCache(mock_redis_client)
        mock_redis_client.keys.return_value = [
            "features:org123:elasticity",
            "features:org123:demand"
        ]
        
        result = await cache.invalidate_features("org123")
        
        assert result is True
        mock_redis_client.keys.assert_called_once_with("features:org123:*")
        mock_redis_client.delete.assert_called_once_with(
            "features:org123:elasticity",
            "features:org123:demand"
        )


class TestRateLimiter:
    """Test RateLimiter class"""
    
    @pytest.mark.asyncio
    async def test_is_allowed_within_limits(self, mock_redis_client, rate_limiter_config):
        """Test rate limiting within limits"""
        rate_limiter = RateLimiter(mock_redis_client, rate_limiter_config)
        mock_redis_client.zcard.return_value = 50  # Within limit
        
        result = await rate_limiter.is_allowed("tenant123")
        
        assert result is True
        mock_redis_client.zadd.assert_called_once()
        mock_redis_client.zremrangebyscore.assert_called_once()
        mock_redis_client.zcard.assert_called_once()
        mock_redis_client.expire.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_is_allowed_exceeded_limit(self, mock_redis_client, rate_limiter_config):
        """Test rate limiting when limit exceeded"""
        rate_limiter = RateLimiter(mock_redis_client, rate_limiter_config)
        mock_redis_client.zcard.return_value = 150  # Exceeds limit
        mock_redis_client.zcount.return_value = 5  # Within burst limit
        
        result = await rate_limiter.is_allowed("tenant123")
        
        assert result is True  # Within burst limit
        mock_redis_client.zcount.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_is_allowed_exceeded_burst(self, mock_redis_client, rate_limiter_config):
        """Test rate limiting when burst limit exceeded"""
        rate_limiter = RateLimiter(mock_redis_client, rate_limiter_config)
        mock_redis_client.zcard.return_value = 150  # Exceeds limit
        mock_redis_client.zcount.return_value = 15  # Exceeds burst limit
        
        result = await rate_limiter.is_allowed("tenant123")
        
        assert result is False
        mock_redis_client.zcount.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_get_usage(self, mock_redis_client, rate_limiter_config):
        """Test getting usage statistics"""
        rate_limiter = RateLimiter(mock_redis_client, rate_limiter_config)
        mock_redis_client.zcard.return_value = 75
        mock_redis_client.zcount.return_value = 5
        
        usage = await rate_limiter.get_usage("tenant123")
        
        assert usage["total_requests"] == 75
        assert usage["recent_requests"] == 5
        assert usage["remaining_requests"] == 25  # 100 - 75
        assert usage["max_requests"] == 100
        assert usage["burst_limit"] == 10
        assert usage["window_size"] == 3600


class TestCacheService:
    """Test CacheService class"""
    
    @pytest.mark.asyncio
    async def test_connect_success(self, cache_config):
        """Test successful connection to Redis"""
        with patch('packages.shared.cache.redis.from_url') as mock_from_url:
            mock_client = AsyncMock()
            mock_client.ping = AsyncMock(return_value=True)
            mock_from_url.return_value = mock_client
            
            service = CacheService(cache_config)
            result = await service.connect()
            
            assert result is True
            assert service.redis_client is not None
            assert service.token_cache is not None
            assert service.recommendation_cache is not None
            assert service.feature_cache is not None
    
    @pytest.mark.asyncio
    async def test_connect_failure(self, cache_config):
        """Test failed connection to Redis"""
        with patch('packages.shared.cache.redis.from_url') as mock_from_url:
            mock_client = AsyncMock()
            mock_client.ping = AsyncMock(side_effect=Exception("Connection failed"))
            mock_from_url.return_value = mock_client
            
            service = CacheService(cache_config)
            result = await service.connect()
            
            assert result is False
    
    @pytest.mark.asyncio
    async def test_get_rate_limiter(self, cache_config, mock_redis_client):
        """Test getting rate limiter for tenant"""
        service = CacheService(cache_config)
        service.redis_client = mock_redis_client
        
        # First call should create new rate limiter
        rate_limiter1 = service.get_rate_limiter("tenant123")
        assert "tenant123" in service.rate_limiters
        
        # Second call should return existing rate limiter
        rate_limiter2 = service.get_rate_limiter("tenant123")
        assert rate_limiter1 is rate_limiter2
    
    @pytest.mark.asyncio
    async def test_health_check_healthy(self, cache_config, mock_redis_client):
        """Test health check when healthy"""
        service = CacheService(cache_config)
        service.redis_client = mock_redis_client
        service.token_cache = TokenCache(mock_redis_client)
        service.recommendation_cache = RecommendationCache(mock_redis_client)
        service.feature_cache = FeatureCache(mock_redis_client)
        
        health = await service.health_check()
        
        assert health["status"] == "healthy"
        assert health["redis_connected"] is True
        assert health["components"]["token_cache"] is True
        assert health["components"]["recommendation_cache"] is True
        assert health["components"]["feature_cache"] is True
    
    @pytest.mark.asyncio
    async def test_health_check_disconnected(self, cache_config):
        """Test health check when disconnected"""
        service = CacheService(cache_config)
        service.redis_client = None
        
        health = await service.health_check()
        
        assert health["status"] == "disconnected"
        assert "error" in health
    
    @pytest.mark.asyncio
    async def test_clear_all_organization(self, cache_config, mock_redis_client):
        """Test clearing cache for specific organization"""
        service = CacheService(cache_config)
        service.redis_client = mock_redis_client
        mock_redis_client.keys.return_value = ["last_rec:org123", "features:org123:elasticity"]
        
        result = await service.clear_all("org123")
        
        assert result is True
        mock_redis_client.keys.assert_called()
        mock_redis_client.delete.assert_called()
    
    @pytest.mark.asyncio
    async def test_clear_all_all(self, cache_config, mock_redis_client):
        """Test clearing all cache data"""
        service = CacheService(cache_config)
        service.redis_client = mock_redis_client
        mock_redis_client.keys.return_value = ["token:user1", "last_rec:org1", "features:org1:model1"]
        
        result = await service.clear_all()
        
        assert result is True
        mock_redis_client.keys.assert_called()
        mock_redis_client.delete.assert_called()


class TestGlobalCacheService:
    """Test global cache service functions"""
    
    @pytest.mark.asyncio
    async def test_get_cache_service(self):
        """Test getting global cache service"""
        with patch('packages.shared.cache.CacheService') as mock_service_class:
            mock_service = AsyncMock()
            mock_service.connect = AsyncMock(return_value=True)
            mock_service_class.return_value = mock_service
            
            service = await get_cache_service()
            
            assert service is mock_service
            mock_service.connect.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_close_cache_service(self):
        """Test closing global cache service"""
        with patch('packages.shared.cache._cache_service') as mock_global_service:
            mock_service = AsyncMock()
            mock_service.disconnect = AsyncMock()
            mock_global_service.__getitem__.return_value = mock_service
            
            await close_cache_service()
            
            mock_service.disconnect.assert_called_once()


if __name__ == "__main__":
    pytest.main([__file__])
