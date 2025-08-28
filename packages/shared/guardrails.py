"""
MAP (Model Access Protocol) and Legal Guardrails System

This module provides:
- MAP protocol for safe model access and validation
- Legal guardrails for pricing constraints and regulations
- Constraint validators for business rules
- Audit logging for compliance and transparency
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple, Union
from uuid import UUID, uuid4

import structlog
from pydantic import BaseModel, Field, validator
from redis.asyncio import Redis

from .cache import get_cache_service


class ConstraintType(str, Enum):
    """Types of constraints that can be applied."""
    MIN_PRICE = "min_price"
    MAX_PRICE = "max_price"
    MAX_INCREASE = "max_increase"
    MAX_DECREASE = "max_decrease"
    COMPETITIVE_PRICE = "competitive_price"
    PROFIT_MARGIN = "profit_margin"
    REGULATORY_LIMIT = "regulatory_limit"
    SEASONAL_ADJUSTMENT = "seasonal_adjustment"
    CUSTOMER_SEGMENT = "customer_segment"
    GEOGRAPHIC_RESTRICTION = "geographic_restriction"


class RegulationType(str, Enum):
    """Types of regulations that can be enforced."""
    PRICE_GOUGING = "price_gouging"
    ANTITRUST = "antitrust"
    CONSUMER_PROTECTION = "consumer_protection"
    FAIR_PRACTICES = "fair_practices"
    TAX_COMPLIANCE = "tax_compliance"
    EXPORT_CONTROLS = "export_controls"


class AuditEventType(str, Enum):
    """Types of audit events that can be logged."""
    PRICE_CHANGE = "price_change"
    CONSTRAINT_VIOLATION = "constraint_violation"
    REGULATION_CHECK = "regulation_check"
    MAP_ACCESS = "map_access"
    MODEL_UPDATE = "model_update"
    VALIDATION_FAILURE = "validation_failure"
    OVERRIDE_APPROVAL = "override_approval"


class ConstraintValidator(BaseModel):
    """Validator for a specific constraint type."""
    constraint_type: ConstraintType
    value: Union[float, int, str, Dict[str, Any]]
    description: str
    is_active: bool = True
    priority: int = Field(default=1, ge=1, le=10)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        use_enum_values = True


class RegulationRule(BaseModel):
    """Rule for regulatory compliance."""
    regulation_type: RegulationType
    jurisdiction: str
    description: str
    rules: Dict[str, Any]
    is_active: bool = True
    effective_date: datetime
    expiry_date: Optional[datetime] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        use_enum_values = True


class MAPRequest(BaseModel):
    """Model Access Protocol request."""
    request_id: UUID = Field(default_factory=uuid4)
    tenant_id: str
    user_id: str
    model_type: str
    operation: str
    parameters: Dict[str, Any]
    context: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    @validator('parameters')
    def validate_parameters(cls, v):
        """Validate that parameters don't contain sensitive data."""
        sensitive_keys = {'password', 'token', 'secret', 'key', 'credential'}
        for key in v.keys():
            if any(sensitive in key.lower() for sensitive in sensitive_keys):
                raise ValueError(f"Sensitive parameter detected: {key}")
        return v


class MAPResponse(BaseModel):
    """Model Access Protocol response."""
    request_id: UUID
    success: bool
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)
    validation_results: List[Dict[str, Any]] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class AuditEvent(BaseModel):
    """Audit event for compliance logging."""
    event_id: UUID = Field(default_factory=uuid4)
    tenant_id: str
    user_id: str
    event_type: AuditEventType
    resource_type: str
    resource_id: Optional[str] = None
    action: str
    details: Dict[str, Any]
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    session_id: Optional[str] = None

    class Config:
        use_enum_values = True


class GuardrailsConfig(BaseModel):
    """Configuration for the guardrails system."""
    enable_constraints: bool = True
    enable_regulations: bool = True
    enable_audit_logging: bool = True
    enable_map_protocol: bool = True
    max_price_increase_percent: float = 50.0
    max_price_decrease_percent: float = 90.0
    min_profit_margin_percent: float = 5.0
    competitive_price_threshold: float = 0.1
    audit_retention_days: int = 2555  # 7 years
    constraint_cache_ttl: int = 3600  # 1 hour
    regulation_cache_ttl: int = 86400  # 24 hours


class ConstraintEngine:
    """Engine for validating business constraints."""
    
    def __init__(self, config: GuardrailsConfig):
        self.config = config
        self.logger = structlog.get_logger(__name__)
        self.constraints: Dict[str, List[ConstraintValidator]] = {}

    async def add_constraint(self, tenant_id: str, constraint: ConstraintValidator) -> bool:
        """Add a constraint for a tenant."""
        if tenant_id not in self.constraints:
            self.constraints[tenant_id] = []
        
        self.constraints[tenant_id].append(constraint)
        self.constraints[tenant_id].sort(key=lambda x: x.priority, reverse=True)
        
        self.logger.info(
            "Constraint added",
            tenant_id=tenant_id,
            constraint_type=constraint.constraint_type,
            priority=constraint.priority
        )
        return True

    async def validate_price_change(
        self, 
        tenant_id: str, 
        product_id: str, 
        current_price: Decimal, 
        new_price: Decimal,
        context: Dict[str, Any]
    ) -> Tuple[bool, List[str], List[Dict[str, Any]]]:
        """Validate a price change against all constraints."""
        violations = []
        warnings = []
        validation_results = []

        if tenant_id not in self.constraints:
            return True, warnings, validation_results

        price_change_percent = ((new_price - current_price) / current_price) * 100

        for constraint in self.constraints[tenant_id]:
            if not constraint.is_active:
                continue

            result = await self._validate_constraint(
                constraint, current_price, new_price, price_change_percent, context
            )
            validation_results.append(result)

            if not result['valid']:
                violations.append(result['message'])
            elif result['warning']:
                warnings.append(result['message'])

        return len(violations) == 0, warnings, validation_results

    async def _validate_constraint(
        self,
        constraint: ConstraintValidator,
        current_price: Decimal,
        new_price: Decimal,
        price_change_percent: float,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Validate a single constraint."""
        result = {
            'constraint_type': constraint.constraint_type,
            'valid': True,
            'warning': False,
            'message': '',
            'metadata': constraint.metadata
        }

        if constraint.constraint_type == ConstraintType.MAX_INCREASE:
            max_increase = constraint.value
            if price_change_percent > max_increase:
                result['valid'] = False
                result['message'] = f"Price increase {price_change_percent:.2f}% exceeds maximum {max_increase}%"

        elif constraint.constraint_type == ConstraintType.MAX_DECREASE:
            max_decrease = abs(constraint.value)
            if price_change_percent < -max_decrease:
                result['valid'] = False
                result['message'] = f"Price decrease {abs(price_change_percent):.2f}% exceeds maximum {max_decrease}%"

        elif constraint.constraint_type == ConstraintType.MIN_PRICE:
            if new_price < Decimal(str(constraint.value)):
                result['valid'] = False
                result['message'] = f"New price {new_price} below minimum {constraint.value}"

        elif constraint.constraint_type == ConstraintType.MAX_PRICE:
            if new_price > Decimal(str(constraint.value)):
                result['valid'] = False
                result['message'] = f"New price {new_price} above maximum {constraint.value}"

        elif constraint.constraint_type == ConstraintType.PROFIT_MARGIN:
            cost = context.get('cost', 0)
            if cost > 0:
                profit_margin = ((new_price - Decimal(str(cost))) / new_price) * 100
                min_margin = constraint.value
                if profit_margin < min_margin:
                    result['valid'] = False
                    result['message'] = f"Profit margin {profit_margin:.2f}% below minimum {min_margin}%"

        return result


class RegulationEngine:
    """Engine for regulatory compliance checks."""
    
    def __init__(self, config: GuardrailsConfig):
        self.config = config
        self.logger = structlog.get_logger(__name__)
        self.regulations: Dict[str, List[RegulationRule]] = {}

    async def add_regulation(self, jurisdiction: str, regulation: RegulationRule) -> bool:
        """Add a regulation for a jurisdiction."""
        if jurisdiction not in self.regulations:
            self.regulations[jurisdiction] = []
        
        self.regulations[jurisdiction].append(regulation)
        
        self.logger.info(
            "Regulation added",
            jurisdiction=jurisdiction,
            regulation_type=regulation.regulation_type,
            effective_date=regulation.effective_date
        )
        return True

    async def check_compliance(
        self,
        jurisdiction: str,
        product_data: Dict[str, Any],
        price_data: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Tuple[bool, List[str], List[Dict[str, Any]]]:
        """Check regulatory compliance for a price change."""
        violations = []
        warnings = []
        compliance_results = []

        if jurisdiction not in self.regulations:
            return True, warnings, compliance_results

        current_time = datetime.utcnow()

        for regulation in self.regulations[jurisdiction]:
            if not regulation.is_active:
                continue

            if current_time < regulation.effective_date:
                continue

            if regulation.expiry_date and current_time > regulation.expiry_date:
                continue

            result = await self._check_regulation(
                regulation, product_data, price_data, context
            )
            compliance_results.append(result)

            if not result['compliant']:
                violations.append(result['message'])
            elif result['warning']:
                warnings.append(result['message'])

        return len(violations) == 0, warnings, compliance_results

    async def _check_regulation(
        self,
        regulation: RegulationRule,
        product_data: Dict[str, Any],
        price_data: Dict[str, Any],
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Check a single regulation."""
        result = {
            'regulation_type': regulation.regulation_type,
            'compliant': True,
            'warning': False,
            'message': '',
            'metadata': regulation.metadata
        }

        if regulation.regulation_type == RegulationType.PRICE_GOUGING:
            # Check for excessive price increases during emergencies
            emergency_multiplier = regulation.rules.get('emergency_multiplier', 1.5)
            current_price = Decimal(str(price_data.get('current_price', 0)))
            new_price = Decimal(str(price_data.get('new_price', 0)))
            
            if current_price > 0 and new_price > current_price * Decimal(str(emergency_multiplier)):
                result['compliant'] = False
                result['message'] = f"Price increase may constitute price gouging during emergency"

        elif regulation.regulation_type == RegulationType.ANTITRUST:
            # Check for anti-competitive pricing practices
            market_share = context.get('market_share', 0)
            max_market_share = regulation.rules.get('max_market_share', 0.3)
            
            if market_share > max_market_share:
                result['warning'] = True
                result['message'] = f"High market share ({market_share:.1%}) may trigger antitrust scrutiny"

        elif regulation.regulation_type == RegulationType.CONSUMER_PROTECTION:
            # Check for deceptive pricing practices
            original_price = price_data.get('original_price')
            new_price = price_data.get('new_price')
            
            if original_price and new_price:
                if new_price > original_price * 1.5:  # 50% increase threshold
                    result['warning'] = True
                    result['message'] = "Large price increase may require consumer notification"

        return result


class AuditLogger:
    """Audit logging system for compliance and transparency."""
    
    def __init__(self, config: GuardrailsConfig, redis_client: Optional[Redis] = None):
        self.config = config
        self.redis_client = redis_client
        self.logger = structlog.get_logger(__name__)

    async def log_event(self, event: AuditEvent) -> bool:
        """Log an audit event."""
        try:
            # Store in Redis for quick access
            if self.redis_client:
                key = f"audit:{event.tenant_id}:{event.event_id}"
                await self.redis_client.setex(
                    key,
                    self.config.audit_retention_days * 86400,
                    event.json()
                )

            # Log to structured logger
            self.logger.info(
                "Audit event logged",
                event_id=str(event.event_id),
                tenant_id=event.tenant_id,
                user_id=event.user_id,
                event_type=event.event_type,
                resource_type=event.resource_type,
                resource_id=event.resource_id,
                action=event.action,
                ip_address=event.ip_address,
                session_id=event.session_id
            )

            return True

        except Exception as e:
            self.logger.error(
                "Failed to log audit event",
                error=str(e),
                event_id=str(event.event_id)
            )
            return False

    async def get_events(
        self,
        tenant_id: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[AuditEventType]] = None,
        limit: int = 100
    ) -> List[AuditEvent]:
        """Retrieve audit events for a tenant."""
        events = []
        
        if self.redis_client:
            pattern = f"audit:{tenant_id}:*"
            keys = await self.redis_client.keys(pattern)
            
            for key in keys[:limit]:
                data = await self.redis_client.get(key)
                if data:
                    event = AuditEvent.parse_raw(data)
                    
                    if start_time and event.timestamp < start_time:
                        continue
                    if end_time and event.timestamp > end_time:
                        continue
                    if event_types and event.event_type not in event_types:
                        continue
                    
                    events.append(event)

        return sorted(events, key=lambda x: x.timestamp, reverse=True)


class MAPProtocol:
    """Model Access Protocol for safe model interactions."""
    
    def __init__(self, config: GuardrailsConfig):
        self.config = config
        self.logger = structlog.get_logger(__name__)
        self.access_patterns: Dict[str, Dict[str, Any]] = {}

    async def register_model(
        self,
        model_type: str,
        access_patterns: Dict[str, Any],
        constraints: List[Dict[str, Any]]
    ) -> bool:
        """Register a model with its access patterns and constraints."""
        self.access_patterns[model_type] = {
            'access_patterns': access_patterns,
            'constraints': constraints,
            'registered_at': datetime.utcnow()
        }
        
        self.logger.info(
            "Model registered with MAP",
            model_type=model_type,
            patterns_count=len(access_patterns),
            constraints_count=len(constraints)
        )
        return True

    async def validate_request(self, request: MAPRequest) -> Tuple[bool, List[str]]:
        """Validate a MAP request."""
        errors = []

        if request.model_type not in self.access_patterns:
            errors.append(f"Unknown model type: {request.model_type}")

        model_config = self.access_patterns.get(request.model_type, {})
        access_patterns = model_config.get('access_patterns', {})
        constraints = model_config.get('constraints', [])

        # Check operation permissions
        if request.operation not in access_patterns:
            errors.append(f"Operation '{request.operation}' not allowed for model '{request.model_type}'")

        # Check parameter constraints
        for constraint in constraints:
            param_name = constraint.get('parameter')
            param_type = constraint.get('type')
            required = constraint.get('required', False)
            min_value = constraint.get('min_value')
            max_value = constraint.get('max_value')

            if param_name in request.parameters:
                param_value = request.parameters[param_name]
                
                if param_type == 'number':
                    try:
                        num_value = float(param_value)
                        if min_value is not None and num_value < min_value:
                            errors.append(f"Parameter '{param_name}' below minimum {min_value}")
                        if max_value is not None and num_value > max_value:
                            errors.append(f"Parameter '{param_name}' above maximum {max_value}")
                    except (ValueError, TypeError):
                        errors.append(f"Parameter '{param_name}' must be numeric")
                
                elif param_type == 'string':
                    if not isinstance(param_value, str):
                        errors.append(f"Parameter '{param_name}' must be string")
                    if min_value and len(param_value) < min_value:
                        errors.append(f"Parameter '{param_name}' too short (min {min_value})")
                    if max_value and len(param_value) > max_value:
                        errors.append(f"Parameter '{param_name}' too long (max {max_value})")
            
            elif required:
                errors.append(f"Required parameter '{param_name}' missing")

        return len(errors) == 0, errors

    async def execute_request(self, request: MAPRequest) -> MAPResponse:
        """Execute a MAP request with validation."""
        is_valid, errors = await self.validate_request(request)
        
        if not is_valid:
            return MAPResponse(
                request_id=request.request_id,
                success=False,
                error=f"Validation failed: {', '.join(errors)}"
            )

        # Here you would typically execute the actual model operation
        # For now, we'll return a mock response
        return MAPResponse(
            request_id=request.request_id,
            success=True,
            data={'message': 'MAP request executed successfully'},
            warnings=['This is a mock implementation']
        )


class GuardrailsService:
    """Main service for managing all guardrails components."""
    
    def __init__(self, config: GuardrailsConfig, redis_client: Optional[Redis] = None):
        self.config = config
        self.constraint_engine = ConstraintEngine(config)
        self.regulation_engine = RegulationEngine(config)
        self.audit_logger = AuditLogger(config, redis_client)
        self.map_protocol = MAPProtocol(config)
        self.logger = structlog.get_logger(__name__)

    async def validate_price_change(
        self,
        tenant_id: str,
        user_id: str,
        product_id: str,
        current_price: Decimal,
        new_price: Decimal,
        jurisdiction: str,
        context: Dict[str, Any],
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        session_id: Optional[str] = None
    ) -> Tuple[bool, List[str], List[Dict[str, Any]]]:
        """Comprehensive validation of a price change."""
        all_violations = []
        all_warnings = []
        all_results = []

        # Validate constraints
        if self.config.enable_constraints:
            constraint_valid, constraint_warnings, constraint_results = (
                await self.constraint_engine.validate_price_change(
                    tenant_id, product_id, current_price, new_price, context
                )
            )
            
            if not constraint_valid:
                all_violations.extend([f"Constraint violation: {v}" for v in constraint_results if not v['valid']])
            all_warnings.extend(constraint_warnings)
            all_results.extend(constraint_results)

        # Check regulations
        if self.config.enable_regulations:
            product_data = context.get('product_data', {})
            price_data = {
                'current_price': current_price,
                'new_price': new_price,
                'original_price': context.get('original_price', current_price)
            }
            
            regulation_compliant, regulation_warnings, regulation_results = (
                await self.regulation_engine.check_compliance(
                    jurisdiction, product_data, price_data, context
                )
            )
            
            if not regulation_compliant:
                all_violations.extend([f"Regulation violation: {v}" for v in regulation_results if not v['compliant']])
            all_warnings.extend(regulation_warnings)
            all_results.extend(regulation_results)

        # Log audit event
        if self.config.enable_audit_logging:
            event = AuditEvent(
                tenant_id=tenant_id,
                user_id=user_id,
                event_type=AuditEventType.PRICE_CHANGE,
                resource_type="product",
                resource_id=product_id,
                action="price_validation",
                details={
                    'current_price': float(current_price),
                    'new_price': float(new_price),
                    'price_change_percent': float(((new_price - current_price) / current_price) * 100),
                    'constraint_violations': len([r for r in all_results if not r.get('valid', True) and 'constraint_type' in r]),
                    'regulation_violations': len([r for r in all_results if not r.get('compliant', True) and 'regulation_type' in r]),
                    'warnings': all_warnings
                },
                ip_address=ip_address,
                user_agent=user_agent,
                session_id=session_id
            )
            await self.audit_logger.log_event(event)

        return len(all_violations) == 0, all_warnings, all_results

    async def execute_map_request(self, request: MAPRequest) -> MAPResponse:
        """Execute a MAP request with full validation and logging."""
        if not self.config.enable_map_protocol:
            return MAPResponse(
                request_id=request.request_id,
                success=False,
                error="MAP protocol is disabled"
            )

        # Log MAP access
        if self.config.enable_audit_logging:
            event = AuditEvent(
                tenant_id=request.tenant_id,
                user_id=request.user_id,
                event_type=AuditEventType.MAP_ACCESS,
                resource_type="model",
                resource_id=request.model_type,
                action=request.operation,
                details={
                    'parameters': request.parameters,
                    'context': request.context
                }
            )
            await self.audit_logger.log_event(event)

        return await self.map_protocol.execute_request(request)

    async def get_audit_events(
        self,
        tenant_id: str,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[AuditEventType]] = None,
        limit: int = 100
    ) -> List[AuditEvent]:
        """Get audit events for a tenant."""
        return await self.audit_logger.get_events(
            tenant_id, start_time, end_time, event_types, limit
        )


# Global service instance
_guardrails_service: Optional[GuardrailsService] = None


async def get_guardrails_service() -> GuardrailsService:
    """Get the global guardrails service instance."""
    global _guardrails_service
    
    if _guardrails_service is None:
        config = GuardrailsConfig()
        cache_service = get_cache_service()
        redis_client = cache_service.redis_client if cache_service else None
        
        _guardrails_service = GuardrailsService(config, redis_client)
    
    return _guardrails_service


async def close_guardrails_service():
    """Close the global guardrails service."""
    global _guardrails_service
    _guardrails_service = None
