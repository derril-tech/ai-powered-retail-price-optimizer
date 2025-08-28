"""
FastAPI middleware for OpenTelemetry instrumentation.
"""

import time
from typing import Optional, Dict, Any
from fastapi import Request, Response
from fastapi.responses import JSONResponse
import logging
from packages.shared.telemetry import get_metrics_collector, get_tracing_helper

logger = logging.getLogger(__name__)


class TelemetryMiddleware:
    """FastAPI middleware for OpenTelemetry instrumentation"""
    
    def __init__(self):
        self._metrics_collector = None
        self._tracing_helper = None
    
    async def __call__(self, request: Request, call_next):
        """Process request with telemetry instrumentation"""
        start_time = time.time()
        
        # Get telemetry services
        if not self._metrics_collector:
            self._metrics_collector = get_metrics_collector()
        if not self._tracing_helper:
            self._tracing_helper = get_tracing_helper()
        
        # Extract request information
        method = request.method
        path = request.url.path
        organization_id = self._extract_organization_id(request)
        
        # Create span for request
        span_attributes = {
            "http.method": method,
            "http.url": str(request.url),
            "http.route": path,
            "http.request_id": request.headers.get("X-Request-ID", ""),
        }
        if organization_id:
            span_attributes["organization_id"] = organization_id
        
        try:
            if self._tracing_helper:
                async with self._tracing_helper.span(f"{method} {path}", span_attributes) as span:
                    # Add request headers as span attributes
                    for key, value in request.headers.items():
                        if key.lower() in ["user-agent", "content-type", "authorization"]:
                            span.set_attribute(f"http.request.header.{key.lower()}", value)
                    
                    # Process request
                    response = await call_next(request)
                    
                    # Add response information
                    span.set_attribute("http.status_code", response.status_code)
                    span.set_attribute("http.response.size", len(response.body) if hasattr(response, 'body') else 0)
                    
                    return response
            else:
                # Fallback without tracing
                response = await call_next(request)
                return response
                
        except Exception as e:
            # Record error in span
            if self._tracing_helper:
                self._tracing_helper.add_event("request.error", {"error": str(e)})
            
            # Record error metrics
            if self._metrics_collector:
                self._metrics_collector.record_error("request_error", organization_id)
            
            # Re-raise the exception
            raise
        finally:
            # Record request metrics
            duration = time.time() - start_time
            if self._metrics_collector:
                self._metrics_collector.record_request(
                    method=method,
                    path=path,
                    status_code=getattr(response, 'status_code', 500),
                    duration=duration
                )
    
    def _extract_organization_id(self, request: Request) -> Optional[str]:
        """Extract organization ID from request"""
        # Try to get from path parameters
        if hasattr(request, "path_params") and request.path_params:
            org_id = request.path_params.get("organization_id")
            if org_id:
                return org_id
        
        # Try to get from header
        org_id = request.headers.get("X-Organization-ID")
        if org_id:
            return org_id
        
        # Try to get from query parameter
        org_id = request.query_params.get("organization_id")
        if org_id:
            return org_id
        
        # Try to get from JWT token (if available)
        if hasattr(request.state, "organization_id"):
            return request.state.organization_id
        
        return None


class MetricsMiddleware:
    """FastAPI middleware for metrics collection only"""
    
    def __init__(self):
        self._metrics_collector = None
    
    async def __call__(self, request: Request, call_next):
        """Process request with metrics collection"""
        start_time = time.time()
        
        # Get metrics collector
        if not self._metrics_collector:
            self._metrics_collector = get_metrics_collector()
        
        # Extract request information
        method = request.method
        path = request.url.path
        organization_id = self._extract_organization_id(request)
        
        try:
            # Process request
            response = await call_next(request)
            return response
        except Exception as e:
            # Record error metrics
            if self._metrics_collector:
                self._metrics_collector.record_error("request_error", organization_id)
            raise
        finally:
            # Record request metrics
            duration = time.time() - start_time
            if self._metrics_collector:
                status_code = getattr(response, 'status_code', 500) if 'response' in locals() else 500
                self._metrics_collector.record_request(
                    method=method,
                    path=path,
                    status_code=status_code,
                    duration=duration
                )
    
    def _extract_organization_id(self, request: Request) -> Optional[str]:
        """Extract organization ID from request"""
        # Try to get from path parameters
        if hasattr(request, "path_params") and request.path_params:
            org_id = request.path_params.get("organization_id")
            if org_id:
                return org_id
        
        # Try to get from header
        org_id = request.headers.get("X-Organization-ID")
        if org_id:
            return org_id
        
        # Try to get from query parameter
        org_id = request.query_params.get("organization_id")
        if org_id:
            return org_id
        
        # Try to get from JWT token (if available)
        if hasattr(request.state, "organization_id"):
            return request.state.organization_id
        
        return None


class BusinessMetricsMiddleware:
    """FastAPI middleware for business-specific metrics"""
    
    def __init__(self):
        self._metrics_collector = None
    
    async def __call__(self, request: Request, call_next):
        """Process request with business metrics collection"""
        # Get metrics collector
        if not self._metrics_collector:
            self._metrics_collector = get_metrics_collector()
        
        # Extract request information
        path = request.url.path
        organization_id = self._extract_organization_id(request)
        
        # Process request
        response = await call_next(request)
        
        # Record business-specific metrics based on endpoint
        if self._metrics_collector and organization_id:
            self._record_business_metrics(path, organization_id, response)
        
        return response
    
    def _record_business_metrics(self, path: str, organization_id: str, response: Response):
        """Record business-specific metrics based on endpoint"""
        try:
            # Optimization endpoints
            if "/optimize" in path and response.status_code == 200:
                # Extract product count from response if available
                product_count = self._extract_product_count(response)
                self._metrics_collector.record_optimization(
                    organization_id=organization_id,
                    product_count=product_count,
                    duration=0.0  # Duration would be captured by main telemetry middleware
                )
            
            # Recommendation endpoints
            elif "/recommendations" in path and response.status_code == 200:
                recommendation_count = self._extract_recommendation_count(response)
                self._metrics_collector.record_recommendation(
                    organization_id=organization_id,
                    recommendation_count=recommendation_count
                )
            
            # Publish endpoints
            elif "/publish" in path and response.status_code in [200, 201]:
                success = response.status_code in [200, 201]
                product_count = self._extract_product_count(response)
                self._metrics_collector.record_publish(
                    organization_id=organization_id,
                    success=success,
                    product_count=product_count
                )
            
            # Simulation endpoints
            elif "/simulation" in path and response.status_code == 200:
                scenario_count = self._extract_scenario_count(response)
                self._metrics_collector.record_simulation(
                    organization_id=organization_id,
                    scenario_count=scenario_count,
                    duration=0.0  # Duration would be captured by main telemetry middleware
                )
        
        except Exception as e:
            logger.warning(f"Failed to record business metrics: {e}")
    
    def _extract_organization_id(self, request: Request) -> Optional[str]:
        """Extract organization ID from request"""
        # Try to get from path parameters
        if hasattr(request, "path_params") and request.path_params:
            org_id = request.path_params.get("organization_id")
            if org_id:
                return org_id
        
        # Try to get from header
        org_id = request.headers.get("X-Organization-ID")
        if org_id:
            return org_id
        
        # Try to get from query parameter
        org_id = request.query_params.get("organization_id")
        if org_id:
            return org_id
        
        # Try to get from JWT token (if available)
        if hasattr(request.state, "organization_id"):
            return request.state.organization_id
        
        return None
    
    def _extract_product_count(self, response: Response) -> int:
        """Extract product count from response"""
        try:
            if hasattr(response, 'body') and response.body:
                import json
                data = json.loads(response.body)
                if isinstance(data, dict):
                    # Try different possible keys
                    for key in ['product_count', 'products_count', 'count', 'total_products']:
                        if key in data:
                            return int(data[key])
                    # Try to count products in list
                    if 'products' in data and isinstance(data['products'], list):
                        return len(data['products'])
        except Exception:
            pass
        return 1  # Default to 1 if we can't extract
    
    def _extract_recommendation_count(self, response: Response) -> int:
        """Extract recommendation count from response"""
        try:
            if hasattr(response, 'body') and response.body:
                import json
                data = json.loads(response.body)
                if isinstance(data, dict):
                    # Try different possible keys
                    for key in ['recommendation_count', 'recommendations_count', 'count', 'total_recommendations']:
                        if key in data:
                            return int(data[key])
                    # Try to count recommendations in list
                    if 'recommendations' in data and isinstance(data['recommendations'], list):
                        return len(data['recommendations'])
        except Exception:
            pass
        return 1  # Default to 1 if we can't extract
    
    def _extract_scenario_count(self, response: Response) -> int:
        """Extract scenario count from response"""
        try:
            if hasattr(response, 'body') and response.body:
                import json
                data = json.loads(response.body)
                if isinstance(data, dict):
                    # Try different possible keys
                    for key in ['scenario_count', 'scenarios_count', 'count', 'total_scenarios']:
                        if key in data:
                            return int(data[key])
                    # Try to count scenarios in list
                    if 'scenarios' in data and isinstance(data['scenarios'], list):
                        return len(data['scenarios'])
        except Exception:
            pass
        return 1  # Default to 1 if we can't extract
