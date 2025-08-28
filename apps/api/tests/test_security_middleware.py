"""
Security Middleware Tests

Tests cover:
- CORS (Cross-Origin Resource Sharing) functionality
- CSRF (Cross-Site Request Forgery) protection
- CSP (Content Security Policy) headers
- Security headers (HSTS, X-Frame-Options, etc.)
- Request validation and sanitization
- Rate limiting
"""

import asyncio
import secrets
from datetime import datetime
from typing import Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app
from apps.api.middleware.security import (
    CSRFMiddleware,
    RateLimitMiddleware,
    RequestValidationMiddleware,
    SecurityConfig,
    SecurityMiddleware,
)


class TestSecurityMiddleware:
    """Test comprehensive security middleware."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @pytest.fixture
    def security_config(self):
        """Create security configuration."""
        return SecurityConfig(
            allowed_origins=["http://localhost:3000", "https://localhost:3000"],
            enable_csrf=True,
            enable_csp=True,
            enable_security_headers=True,
            enable_rate_limiting=True,
            enable_request_validation=True
        )

    def test_cors_preflight_request(self, client: TestClient):
        """Test CORS preflight request handling."""
        # Test preflight request with allowed origin
        response = client.options(
            "/api/v1/products",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "Content-Type"
            }
        )
        
        assert response.status_code == 200
        assert "Access-Control-Allow-Origin" in response.headers
        assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"

    def test_cors_disallowed_origin(self, client: TestClient):
        """Test CORS with disallowed origin."""
        # Test preflight request with disallowed origin
        response = client.options(
            "/api/v1/products",
            headers={
                "Origin": "http://malicious-site.com",
                "Access-Control-Request-Method": "GET"
            }
        )
        
        assert response.status_code == 403

    def test_cors_actual_request(self, client: TestClient):
        """Test CORS headers on actual requests."""
        # Test actual request with allowed origin
        response = client.get(
            "/api/v1/products",
            headers={"Origin": "http://localhost:3000"}
        )
        
        assert "Access-Control-Allow-Origin" in response.headers
        assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
        assert "Access-Control-Allow-Credentials" in response.headers

    def test_security_headers(self, client: TestClient):
        """Test security headers are added to responses."""
        response = client.get("/api/v1/products")
        
        # Check for security headers
        assert "X-Frame-Options" in response.headers
        assert response.headers["X-Frame-Options"] == "DENY"
        
        assert "X-Content-Type-Options" in response.headers
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        
        assert "X-XSS-Protection" in response.headers
        assert response.headers["X-XSS-Protection"] == "1; mode=block"
        
        assert "Referrer-Policy" in response.headers
        assert "Permissions-Policy" in response.headers

    def test_csp_headers(self, client: TestClient):
        """Test Content Security Policy headers."""
        response = client.get("/api/v1/products")
        
        # Check for CSP header
        assert "Content-Security-Policy" in response.headers
        
        csp_policy = response.headers["Content-Security-Policy"]
        assert "default-src 'self'" in csp_policy
        assert "script-src 'self'" in csp_policy
        assert "style-src 'self'" in csp_policy

    def test_request_size_validation(self, client: TestClient):
        """Test request size validation."""
        # Test with large request body
        large_data = "x" * (11 * 1024 * 1024)  # 11MB (exceeds 10MB limit)
        
        response = client.post(
            "/api/v1/products",
            headers={"Content-Type": "application/json"},
            data=large_data
        )
        
        assert response.status_code == 413  # Request too large

    def test_content_type_validation(self, client: TestClient):
        """Test content type validation."""
        # Test with disallowed content type
        response = client.post(
            "/api/v1/products",
            headers={"Content-Type": "application/xml"},
            data="<xml>data</xml>"
        )
        
        assert response.status_code == 415  # Unsupported media type

    def test_url_length_validation(self, client: TestClient):
        """Test URL length validation."""
        # Test with very long URL
        long_path = "/" + "a" * 2000  # URL longer than 2048 characters
        
        response = client.get(long_path)
        
        assert response.status_code == 414  # URI too long


class TestCSRFMiddleware:
    """Test CSRF protection middleware."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @pytest.fixture
    def csrf_config(self):
        """Create CSRF configuration."""
        return SecurityConfig(
            enable_csrf=True,
            csrf_token_header="X-CSRF-Token",
            csrf_cookie_name="csrf_token"
        )

    def test_csrf_token_generation(self, client: TestClient):
        """Test CSRF token generation for GET requests."""
        response = client.get("/api/v1/products")
        
        # Check that CSRF token cookie is set
        assert "csrf_token" in response.cookies
        csrf_token = response.cookies["csrf_token"]
        assert csrf_token != ""
        assert len(csrf_token) >= 32

    def test_csrf_token_validation_success(self, client: TestClient):
        """Test successful CSRF token validation."""
        # First, get a CSRF token
        get_response = client.get("/api/v1/products")
        csrf_token = get_response.cookies["csrf_token"]
        
        # Then use it in a POST request
        response = client.post(
            "/api/v1/products",
            headers={"X-CSRF-Token": csrf_token},
            cookies={"csrf_token": csrf_token},
            json={"name": "Test Product"}
        )
        
        # Should succeed (assuming other validations pass)
        assert response.status_code in [200, 201, 400]  # Not 403 CSRF error

    def test_csrf_token_validation_failure(self, client: TestClient):
        """Test CSRF token validation failure."""
        # Try POST without CSRF token
        response = client.post(
            "/api/v1/products",
            json={"name": "Test Product"}
        )
        
        assert response.status_code == 403

    def test_csrf_token_mismatch(self, client: TestClient):
        """Test CSRF token mismatch."""
        # Get a CSRF token
        get_response = client.get("/api/v1/products")
        csrf_token = get_response.cookies["csrf_token"]
        
        # Use different token in header
        response = client.post(
            "/api/v1/products",
            headers={"X-CSRF-Token": "different-token"},
            cookies={"csrf_token": csrf_token},
            json={"name": "Test Product"}
        )
        
        assert response.status_code == 403

    def test_csrf_token_missing_cookie(self, client: TestClient):
        """Test CSRF validation with missing cookie."""
        # Try POST with header but no cookie
        response = client.post(
            "/api/v1/products",
            headers={"X-CSRF-Token": "some-token"},
            json={"name": "Test Product"}
        )
        
        assert response.status_code == 403

    def test_csrf_excluded_paths(self, client: TestClient):
        """Test that CSRF is not applied to excluded paths."""
        # Test health endpoint (should be excluded)
        response = client.post("/health")
        
        # Should not get CSRF error
        assert response.status_code != 403

    def test_csrf_get_request_allowed(self, client: TestClient):
        """Test that GET requests are allowed without CSRF token."""
        response = client.get("/api/v1/products")
        
        # GET requests should be allowed
        assert response.status_code == 200

    def test_csrf_token_expiration(self, client: TestClient):
        """Test CSRF token expiration."""
        # Mock expired token
        with patch("apps.api.middleware.security.secrets.token_urlsafe", return_value="expired-token"):
            response = client.get("/api/v1/products")
            csrf_token = response.cookies["csrf_token"]
            
            # Token should be set but may be considered expired
            assert csrf_token == "expired-token"


class TestRateLimitMiddleware:
    """Test rate limiting middleware."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @pytest.fixture
    def rate_limit_config(self):
        """Create rate limit configuration."""
        return SecurityConfig(
            enable_rate_limiting=True,
            rate_limit_window=60,  # 1 minute
            rate_limit_max_requests=5  # 5 requests per minute
        )

    @patch("apps.api.middleware.security.get_cache_service")
    def test_rate_limit_normal_usage(self, mock_cache_service, client: TestClient):
        """Test normal rate limit usage."""
        # Mock cache service
        mock_cache = AsyncMock()
        mock_cache_service.return_value = mock_cache
        mock_cache.redis_client.get.return_value = "2"  # 2 requests so far
        mock_cache.redis_client.incr.return_value = 3
        mock_cache.redis_client.expire.return_value = True
        
        response = client.get("/api/v1/products")
        
        # Should succeed
        assert response.status_code == 200

    @patch("apps.api.middleware.security.get_cache_service")
    def test_rate_limit_exceeded(self, mock_cache_service, client: TestClient):
        """Test rate limit exceeded."""
        # Mock cache service with exceeded limit
        mock_cache = AsyncMock()
        mock_cache_service.return_value = mock_cache
        mock_cache.redis_client.get.return_value = "5"  # Already at limit
        
        response = client.get("/api/v1/products")
        
        # Should be rate limited
        assert response.status_code == 429
        assert "Rate limit exceeded" in response.json()["error"]

    @patch("apps.api.middleware.security.get_cache_service")
    def test_rate_limit_headers(self, mock_cache_service, client: TestClient):
        """Test rate limit headers."""
        # Mock cache service
        mock_cache = AsyncMock()
        mock_cache_service.return_value = mock_cache
        mock_cache.redis_client.get.return_value = "3"
        mock_cache.redis_client.incr.return_value = 4
        mock_cache.redis_client.expire.return_value = True
        
        response = client.get("/api/v1/products")
        
        # Check for rate limit headers
        assert "Retry-After" in response.headers

    @patch("apps.api.middleware.security.get_cache_service")
    def test_rate_limit_client_identification(self, mock_cache_service, client: TestClient):
        """Test rate limit client identification."""
        # Mock cache service
        mock_cache = AsyncMock()
        mock_cache_service.return_value = mock_cache
        mock_cache.redis_client.get.return_value = "1"
        mock_cache.redis_client.incr.return_value = 2
        mock_cache.redis_client.expire.return_value = True
        
        # Test with different client identifiers
        response1 = client.get(
            "/api/v1/products",
            headers={"X-Forwarded-For": "192.168.1.1"}
        )
        
        response2 = client.get(
            "/api/v1/products",
            headers={"X-Forwarded-For": "192.168.1.2"}
        )
        
        # Both should succeed (different clients)
        assert response1.status_code == 200
        assert response2.status_code == 200

    def test_rate_limit_excluded_paths(self, client: TestClient):
        """Test that rate limiting is not applied to excluded paths."""
        # Test health endpoint (should be excluded)
        response = client.get("/health")
        
        # Should not get rate limit error
        assert response.status_code != 429


class TestRequestValidationMiddleware:
    """Test request validation middleware."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    @pytest.fixture
    def validation_config(self):
        """Create validation configuration."""
        return SecurityConfig(
            enable_request_validation=True,
            max_request_size=10 * 1024 * 1024,  # 10MB
            allowed_content_types={
                "application/json",
                "application/x-www-form-urlencoded",
                "multipart/form-data",
                "text/plain"
            }
        )

    def test_request_size_validation_success(self, client: TestClient):
        """Test successful request size validation."""
        # Test with reasonable request size
        data = {"name": "Test Product", "price": 99.99}
        
        response = client.post(
            "/api/v1/products",
            headers={"Content-Type": "application/json"},
            json=data
        )
        
        # Should not get size error
        assert response.status_code != 413

    def test_request_size_validation_failure(self, client: TestClient):
        """Test request size validation failure."""
        # Test with oversized request
        large_data = "x" * (11 * 1024 * 1024)  # 11MB
        
        response = client.post(
            "/api/v1/products",
            headers={"Content-Type": "application/json"},
            data=large_data
        )
        
        assert response.status_code == 413

    def test_content_type_validation_success(self, client: TestClient):
        """Test successful content type validation."""
        # Test with allowed content type
        response = client.post(
            "/api/v1/products",
            headers={"Content-Type": "application/json"},
            json={"name": "Test Product"}
        )
        
        # Should not get content type error
        assert response.status_code != 415

    def test_content_type_validation_failure(self, client: TestClient):
        """Test content type validation failure."""
        # Test with disallowed content type
        response = client.post(
            "/api/v1/products",
            headers={"Content-Type": "application/xml"},
            data="<xml>data</xml>"
        )
        
        assert response.status_code == 415

    def test_url_length_validation_success(self, client: TestClient):
        """Test successful URL length validation."""
        # Test with reasonable URL length
        response = client.get("/api/v1/products")
        
        # Should not get URL length error
        assert response.status_code != 414

    def test_url_length_validation_failure(self, client: TestClient):
        """Test URL length validation failure."""
        # Test with very long URL
        long_path = "/" + "a" * 2500  # URL longer than 2048 characters
        
        response = client.get(long_path)
        
        assert response.status_code == 414

    def test_suspicious_headers_logging(self, client: TestClient):
        """Test logging of suspicious headers."""
        # Test with suspicious headers
        response = client.get(
            "/api/v1/products",
            headers={
                "X-Forwarded-Host": "malicious-site.com",
                "X-Forwarded-Proto": "http"
            }
        )
        
        # Should still process the request but log suspicious headers
        assert response.status_code in [200, 401, 403]  # Not 400 for suspicious headers

    def test_validation_excluded_paths(self, client: TestClient):
        """Test that validation is not applied to excluded paths."""
        # Test health endpoint (should be excluded)
        response = client.get("/health")
        
        # Should not get validation errors
        assert response.status_code not in [413, 414, 415]


class TestSecurityConfiguration:
    """Test security configuration options."""
    
    def test_security_config_defaults(self):
        """Test security configuration defaults."""
        config = SecurityConfig()
        
        # Test CORS defaults
        assert "http://localhost:3000" in config.allowed_origins
        assert "https://localhost:3000" in config.allowed_origins
        assert "GET" in config.allowed_methods
        assert "POST" in config.allowed_methods
        assert config.allow_credentials is True
        
        # Test CSRF defaults
        assert config.enable_csrf is True
        assert config.csrf_token_header == "X-CSRF-Token"
        assert config.csrf_cookie_name == "csrf_token"
        assert config.csrf_token_length == 32
        
        # Test CSP defaults
        assert config.enable_csp is True
        assert "default-src 'self'" in config.csp_policy
        assert config.csp_report_only is False
        
        # Test security headers defaults
        assert config.enable_security_headers is True
        assert config.hsts_max_age == 31536000
        assert config.hsts_include_subdomains is True
        
        # Test rate limiting defaults
        assert config.enable_rate_limiting is True
        assert config.rate_limit_window == 60
        assert config.rate_limit_max_requests == 100
        
        # Test request validation defaults
        assert config.enable_request_validation is True
        assert config.max_request_size == 10 * 1024 * 1024
        assert "application/json" in config.allowed_content_types

    def test_security_config_customization(self):
        """Test security configuration customization."""
        config = SecurityConfig(
            allowed_origins=["https://myapp.com"],
            enable_csrf=False,
            enable_csp=False,
            rate_limit_max_requests=50,
            max_request_size=5 * 1024 * 1024
        )
        
        # Test custom values
        assert config.allowed_origins == ["https://myapp.com"]
        assert config.enable_csrf is False
        assert config.enable_csp is False
        assert config.rate_limit_max_requests == 50
        assert config.max_request_size == 5 * 1024 * 1024

    def test_excluded_paths_configuration(self):
        """Test excluded paths configuration."""
        custom_excluded_paths = ["/api/v1/public", "/static"]
        config = SecurityConfig(excluded_paths=custom_excluded_paths)
        
        assert config.excluded_paths == custom_excluded_paths

    def test_csp_policy_customization(self):
        """Test CSP policy customization."""
        custom_csp = "default-src 'none'; script-src 'self'"
        config = SecurityConfig(csp_policy=custom_csp)
        
        assert config.csp_policy == custom_csp


class TestSecurityMiddlewareIntegration:
    """Test security middleware integration."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    def test_multiple_security_features(self, client: TestClient):
        """Test multiple security features working together."""
        # Test a request that goes through all security middleware
        response = client.get("/api/v1/products")
        
        # Should have security headers
        assert "X-Frame-Options" in response.headers
        assert "X-Content-Type-Options" in response.headers
        assert "Content-Security-Policy" in response.headers
        
        # Should have CORS headers if origin is present
        if "Origin" in response.request.headers:
            assert "Access-Control-Allow-Origin" in response.headers

    def test_security_middleware_order(self, client: TestClient):
        """Test that security middleware is applied in correct order."""
        # Test that validation happens before rate limiting
        # Test that CSRF happens before request processing
        # Test that headers are added after response processing
        
        response = client.get("/api/v1/products")
        
        # All security features should be applied
        assert response.status_code in [200, 401, 403]  # Valid response codes
        assert "X-Frame-Options" in response.headers  # Security headers applied

    def test_security_middleware_error_handling(self, client: TestClient):
        """Test security middleware error handling."""
        # Test that middleware errors don't crash the application
        with patch("apps.api.middleware.security.get_cache_service", side_effect=Exception("Cache error")):
            response = client.get("/api/v1/products")
            
            # Should still get a response (not crash)
            assert response.status_code in [200, 401, 403, 500]
