"""
FastAPI Routes for MAP/Legal Guardrails Management

This module provides endpoints for:
- Managing constraints and regulations
- Accessing audit logs
- MAP protocol operations
- Guardrails configuration
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from packages.shared.guardrails import (
    AuditEvent,
    AuditEventType,
    ConstraintType,
    ConstraintValidator,
    GuardrailsService,
    MAPRequest,
    MAPResponse,
    RegulationRule,
    RegulationType,
    get_guardrails_service,
)

router = APIRouter(prefix="/api/v1/guardrails", tags=["guardrails"])
logger = structlog.get_logger(__name__)


# Request/Response Models
class ConstraintCreateRequest(BaseModel):
    """Request to create a new constraint."""
    constraint_type: ConstraintType
    value: Any
    description: str
    is_active: bool = True
    priority: int = Field(default=1, ge=1, le=10)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ConstraintUpdateRequest(BaseModel):
    """Request to update an existing constraint."""
    value: Optional[Any] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    priority: Optional[int] = Field(None, ge=1, le=10)
    metadata: Optional[Dict[str, Any]] = None


class RegulationCreateRequest(BaseModel):
    """Request to create a new regulation."""
    regulation_type: RegulationType
    jurisdiction: str
    description: str
    rules: Dict[str, Any]
    is_active: bool = True
    effective_date: datetime
    expiry_date: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RegulationUpdateRequest(BaseModel):
    """Request to update an existing regulation."""
    description: Optional[str] = None
    rules: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None
    expiry_date: Optional[datetime] = None
    metadata: Optional[Dict[str, Any]] = None


class PriceValidationRequest(BaseModel):
    """Request to validate a price change."""
    product_id: str
    current_price: Decimal
    new_price: Decimal
    jurisdiction: str = "default"
    context: Dict[str, Any] = Field(default_factory=dict)


class PriceValidationResponse(BaseModel):
    """Response from price validation."""
    is_valid: bool
    warnings: List[str]
    violations: List[str]
    validation_results: List[Dict[str, Any]]


class MAPRequestModel(BaseModel):
    """MAP protocol request model."""
    model_type: str
    operation: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    context: Dict[str, Any] = Field(default_factory=dict)


class AuditEventResponse(BaseModel):
    """Response model for audit events."""
    event_id: UUID
    tenant_id: str
    user_id: str
    event_type: AuditEventType
    resource_type: str
    resource_id: Optional[str]
    action: str
    details: Dict[str, Any]
    ip_address: Optional[str]
    user_agent: Optional[str]
    timestamp: datetime
    session_id: Optional[str]


class GuardrailsStatsResponse(BaseModel):
    """Response model for guardrails statistics."""
    total_constraints: int
    active_constraints: int
    total_regulations: int
    active_regulations: int
    audit_events_today: int
    audit_events_week: int
    validation_failures_today: int
    map_requests_today: int


# Dependency to get guardrails service
async def get_guardrails_service_dep() -> GuardrailsService:
    """Dependency to get the guardrails service."""
    return await get_guardrails_service()


# Constraint Management Endpoints
@router.post("/constraints", response_model=Dict[str, Any])
async def create_constraint(
    request: ConstraintCreateRequest,
    tenant_id: str = Query(..., description="Tenant ID"),
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """Create a new constraint for a tenant."""
    try:
        constraint = ConstraintValidator(
            constraint_type=request.constraint_type,
            value=request.value,
            description=request.description,
            is_active=request.is_active,
            priority=request.priority,
            metadata=request.metadata
        )
        
        success = await guardrails_service.constraint_engine.add_constraint(
            tenant_id, constraint
        )
        
        if success:
            logger.info(
                "Constraint created",
                tenant_id=tenant_id,
                constraint_type=request.constraint_type,
                priority=request.priority
            )
            return {
                "success": True,
                "message": "Constraint created successfully",
                "constraint": constraint.dict()
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to create constraint")
            
    except Exception as e:
        logger.error(
            "Failed to create constraint",
            error=str(e),
            tenant_id=tenant_id
        )
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/constraints", response_model=List[Dict[str, Any]])
async def list_constraints(
    tenant_id: str = Query(..., description="Tenant ID"),
    constraint_type: Optional[ConstraintType] = Query(None, description="Filter by constraint type"),
    active_only: bool = Query(True, description="Show only active constraints"),
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """List constraints for a tenant."""
    try:
        constraints = guardrails_service.constraint_engine.constraints.get(tenant_id, [])
        
        # Apply filters
        if constraint_type:
            constraints = [c for c in constraints if c.constraint_type == constraint_type]
        
        if active_only:
            constraints = [c for c in constraints if c.is_active]
        
        return [constraint.dict() for constraint in constraints]
        
    except Exception as e:
        logger.error(
            "Failed to list constraints",
            error=str(e),
            tenant_id=tenant_id
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/constraints/{constraint_index}")
async def delete_constraint(
    constraint_index: int,
    tenant_id: str = Query(..., description="Tenant ID"),
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """Delete a constraint by index."""
    try:
        constraints = guardrails_service.constraint_engine.constraints.get(tenant_id, [])
        
        if constraint_index >= len(constraints):
            raise HTTPException(status_code=404, detail="Constraint not found")
        
        constraint = constraints.pop(constraint_index)
        
        logger.info(
            "Constraint deleted",
            tenant_id=tenant_id,
            constraint_type=constraint.constraint_type
        )
        
        return {"success": True, "message": "Constraint deleted successfully"}
        
    except Exception as e:
        logger.error(
            "Failed to delete constraint",
            error=str(e),
            tenant_id=tenant_id,
            constraint_index=constraint_index
        )
        raise HTTPException(status_code=500, detail=str(e))


# Regulation Management Endpoints
@router.post("/regulations", response_model=Dict[str, Any])
async def create_regulation(
    request: RegulationCreateRequest,
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """Create a new regulation for a jurisdiction."""
    try:
        regulation = RegulationRule(
            regulation_type=request.regulation_type,
            jurisdiction=request.jurisdiction,
            description=request.description,
            rules=request.rules,
            is_active=request.is_active,
            effective_date=request.effective_date,
            expiry_date=request.expiry_date,
            metadata=request.metadata
        )
        
        success = await guardrails_service.regulation_engine.add_regulation(
            request.jurisdiction, regulation
        )
        
        if success:
            logger.info(
                "Regulation created",
                jurisdiction=request.jurisdiction,
                regulation_type=request.regulation_type
            )
            return {
                "success": True,
                "message": "Regulation created successfully",
                "regulation": regulation.dict()
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to create regulation")
            
    except Exception as e:
        logger.error(
            "Failed to create regulation",
            error=str(e),
            jurisdiction=request.jurisdiction
        )
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/regulations", response_model=List[Dict[str, Any]])
async def list_regulations(
    jurisdiction: Optional[str] = Query(None, description="Filter by jurisdiction"),
    regulation_type: Optional[RegulationType] = Query(None, description="Filter by regulation type"),
    active_only: bool = Query(True, description="Show only active regulations"),
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """List regulations."""
    try:
        all_regulations = []
        
        for jur, regulations in guardrails_service.regulation_engine.regulations.items():
            if jurisdiction and jur != jurisdiction:
                continue
                
            for regulation in regulations:
                # Apply filters
                if regulation_type and regulation.regulation_type != regulation_type:
                    continue
                    
                if active_only and not regulation.is_active:
                    continue
                    
                # Add jurisdiction to the response
                reg_dict = regulation.dict()
                reg_dict["jurisdiction"] = jur
                all_regulations.append(reg_dict)
        
        return all_regulations
        
    except Exception as e:
        logger.error("Failed to list regulations", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


# Price Validation Endpoints
@router.post("/validate-price", response_model=PriceValidationResponse)
async def validate_price_change(
    request: PriceValidationRequest,
    tenant_id: str = Query(..., description="Tenant ID"),
    user_id: str = Query(..., description="User ID"),
    ip_address: Optional[str] = Query(None, description="IP address"),
    user_agent: Optional[str] = Query(None, description="User agent"),
    session_id: Optional[str] = Query(None, description="Session ID"),
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """Validate a price change against all constraints and regulations."""
    try:
        is_valid, warnings, results = await guardrails_service.validate_price_change(
            tenant_id=tenant_id,
            user_id=user_id,
            product_id=request.product_id,
            current_price=request.current_price,
            new_price=request.new_price,
            jurisdiction=request.jurisdiction,
            context=request.context,
            ip_address=ip_address,
            user_agent=user_agent,
            session_id=session_id
        )
        
        # Extract violations from results
        violations = []
        for result in results:
            if not result.get('valid', True) and 'message' in result:
                violations.append(result['message'])
        
        return PriceValidationResponse(
            is_valid=is_valid,
            warnings=warnings,
            violations=violations,
            validation_results=results
        )
        
    except Exception as e:
        logger.error(
            "Price validation failed",
            error=str(e),
            tenant_id=tenant_id,
            product_id=request.product_id
        )
        raise HTTPException(status_code=500, detail=str(e))


# MAP Protocol Endpoints
@router.post("/map/request", response_model=MAPResponse)
async def execute_map_request(
    request: MAPRequestModel,
    tenant_id: str = Query(..., description="Tenant ID"),
    user_id: str = Query(..., description="User ID"),
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """Execute a MAP protocol request."""
    try:
        map_request = MAPRequest(
            tenant_id=tenant_id,
            user_id=user_id,
            model_type=request.model_type,
            operation=request.operation,
            parameters=request.parameters,
            context=request.context
        )
        
        response = await guardrails_service.execute_map_request(map_request)
        return response
        
    except Exception as e:
        logger.error(
            "MAP request failed",
            error=str(e),
            tenant_id=tenant_id,
            model_type=request.model_type
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/map/register")
async def register_model(
    model_type: str = Query(..., description="Model type"),
    access_patterns: Dict[str, Any] = Query(..., description="Access patterns"),
    constraints: List[Dict[str, Any]] = Query(..., description="Parameter constraints"),
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """Register a model with MAP protocol."""
    try:
        success = await guardrails_service.map_protocol.register_model(
            model_type, access_patterns, constraints
        )
        
        if success:
            return {"success": True, "message": "Model registered successfully"}
        else:
            raise HTTPException(status_code=500, detail="Failed to register model")
            
    except Exception as e:
        logger.error("Failed to register model", error=str(e), model_type=model_type)
        raise HTTPException(status_code=400, detail=str(e))


# Audit Log Endpoints
@router.get("/audit/events", response_model=List[AuditEventResponse])
async def get_audit_events(
    tenant_id: str = Query(..., description="Tenant ID"),
    start_time: Optional[datetime] = Query(None, description="Start time filter"),
    end_time: Optional[datetime] = Query(None, description="End time filter"),
    event_types: Optional[List[AuditEventType]] = Query(None, description="Event type filter"),
    limit: int = Query(100, le=1000, description="Maximum number of events"),
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """Get audit events for a tenant."""
    try:
        events = await guardrails_service.get_audit_events(
            tenant_id=tenant_id,
            start_time=start_time,
            end_time=end_time,
            event_types=event_types,
            limit=limit
        )
        
        return [AuditEventResponse(**event.dict()) for event in events]
        
    except Exception as e:
        logger.error(
            "Failed to get audit events",
            error=str(e),
            tenant_id=tenant_id
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/audit/events/{event_id}", response_model=AuditEventResponse)
async def get_audit_event(
    event_id: UUID,
    tenant_id: str = Query(..., description="Tenant ID"),
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """Get a specific audit event."""
    try:
        events = await guardrails_service.get_audit_events(
            tenant_id=tenant_id,
            limit=1000  # Get more events to find the specific one
        )
        
        for event in events:
            if event.event_id == event_id:
                return AuditEventResponse(**event.dict())
        
        raise HTTPException(status_code=404, detail="Audit event not found")
        
    except Exception as e:
        logger.error(
            "Failed to get audit event",
            error=str(e),
            tenant_id=tenant_id,
            event_id=str(event_id)
        )
        raise HTTPException(status_code=500, detail=str(e))


# Statistics Endpoints
@router.get("/stats", response_model=GuardrailsStatsResponse)
async def get_guardrails_stats(
    tenant_id: str = Query(..., description="Tenant ID"),
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """Get guardrails statistics."""
    try:
        # Get constraint stats
        constraints = guardrails_service.constraint_engine.constraints.get(tenant_id, [])
        total_constraints = len(constraints)
        active_constraints = len([c for c in constraints if c.is_active])
        
        # Get regulation stats
        total_regulations = sum(len(regs) for regs in guardrails_service.regulation_engine.regulations.values())
        active_regulations = sum(
            len([r for r in regs if r.is_active]) 
            for regs in guardrails_service.regulation_engine.regulations.values()
        )
        
        # Get audit stats
        today = datetime.utcnow().date()
        week_ago = today - timedelta(days=7)
        
        today_events = await guardrails_service.get_audit_events(
            tenant_id=tenant_id,
            start_time=datetime.combine(today, datetime.min.time()),
            end_time=datetime.combine(today, datetime.max.time())
        )
        
        week_events = await guardrails_service.get_audit_events(
            tenant_id=tenant_id,
            start_time=datetime.combine(week_ago, datetime.min.time())
        )
        
        # Count specific event types
        validation_failures_today = len([
            e for e in today_events 
            if e.event_type == AuditEventType.VALIDATION_FAILURE
        ])
        
        map_requests_today = len([
            e for e in today_events 
            if e.event_type == AuditEventType.MAP_ACCESS
        ])
        
        return GuardrailsStatsResponse(
            total_constraints=total_constraints,
            active_constraints=active_constraints,
            total_regulations=total_regulations,
            active_regulations=active_regulations,
            audit_events_today=len(today_events),
            audit_events_week=len(week_events),
            validation_failures_today=validation_failures_today,
            map_requests_today=map_requests_today
        )
        
    except Exception as e:
        logger.error(
            "Failed to get guardrails stats",
            error=str(e),
            tenant_id=tenant_id
        )
        raise HTTPException(status_code=500, detail=str(e))


# Health Check Endpoint
@router.get("/health")
async def guardrails_health(
    guardrails_service: GuardrailsService = Depends(get_guardrails_service_dep)
):
    """Check the health of the guardrails system."""
    try:
        # Basic health checks
        health_status = {
            "status": "healthy",
            "timestamp": datetime.utcnow(),
            "components": {
                "constraint_engine": "healthy",
                "regulation_engine": "healthy",
                "audit_logger": "healthy",
                "map_protocol": "healthy"
            }
        }
        
        # Check Redis connection for audit logger
        if guardrails_service.audit_logger.redis_client:
            try:
                await guardrails_service.audit_logger.redis_client.ping()
                health_status["components"]["redis"] = "healthy"
            except Exception:
                health_status["components"]["redis"] = "unhealthy"
                health_status["status"] = "degraded"
        
        return health_status
        
    except Exception as e:
        logger.error("Guardrails health check failed", error=str(e))
        return {
            "status": "unhealthy",
            "timestamp": datetime.utcnow(),
            "error": str(e)
        }
