"""
Unit tests for MAP/Legal Guardrails System

Tests cover:
- Constraint validation
- Regulation compliance checking
- Audit logging
- MAP protocol
- Guardrails service integration
"""

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from pydantic import ValidationError

from packages.shared.guardrails import (
    AuditEvent,
    AuditEventType,
    ConstraintEngine,
    ConstraintType,
    ConstraintValidator,
    GuardrailsConfig,
    GuardrailsService,
    MAPProtocol,
    MAPRequest,
    MAPResponse,
    RegulationEngine,
    RegulationRule,
    RegulationType,
    get_guardrails_service,
)


class TestConstraintValidator:
    """Test constraint validator model."""
    
    def test_valid_constraint(self):
        """Test creating a valid constraint."""
        constraint = ConstraintValidator(
            constraint_type=ConstraintType.MAX_INCREASE,
            value=50.0,
            description="Maximum 50% price increase",
            priority=5
        )
        
        assert constraint.constraint_type == ConstraintType.MAX_INCREASE
        assert constraint.value == 50.0
        assert constraint.description == "Maximum 50% price increase"
        assert constraint.priority == 5
        assert constraint.is_active is True

    def test_invalid_priority(self):
        """Test constraint with invalid priority."""
        with pytest.raises(ValidationError):
            ConstraintValidator(
                constraint_type=ConstraintType.MAX_INCREASE,
                value=50.0,
                description="Test",
                priority=15  # Should be 1-10
            )


class TestRegulationRule:
    """Test regulation rule model."""
    
    def test_valid_regulation(self):
        """Test creating a valid regulation."""
        regulation = RegulationRule(
            regulation_type=RegulationType.PRICE_GOUGING,
            jurisdiction="CA",
            description="California price gouging law",
            rules={"emergency_multiplier": 1.5},
            effective_date=datetime.utcnow()
        )
        
        assert regulation.regulation_type == RegulationType.PRICE_GOUGING
        assert regulation.jurisdiction == "CA"
        assert regulation.rules["emergency_multiplier"] == 1.5
        assert regulation.is_active is True


class TestMAPRequest:
    """Test MAP request model."""
    
    def test_valid_request(self):
        """Test creating a valid MAP request."""
        request = MAPRequest(
            tenant_id="tenant1",
            user_id="user1",
            model_type="pricing_model",
            operation="predict",
            parameters={"price": 100.0}
        )
        
        assert request.tenant_id == "tenant1"
        assert request.user_id == "user1"
        assert request.model_type == "pricing_model"
        assert request.operation == "predict"
        assert request.parameters["price"] == 100.0

    def test_sensitive_parameter_validation(self):
        """Test that sensitive parameters are rejected."""
        with pytest.raises(ValidationError):
            MAPRequest(
                tenant_id="tenant1",
                user_id="user1",
                model_type="model",
                operation="predict",
                parameters={"password": "secret"}
            )


class TestConstraintEngine:
    """Test constraint engine functionality."""
    
    @pytest.fixture
    def engine(self):
        """Create a constraint engine for testing."""
        config = GuardrailsConfig()
        return ConstraintEngine(config)

    @pytest.mark.asyncio
    async def test_add_constraint(self, engine):
        """Test adding a constraint."""
        constraint = ConstraintValidator(
            constraint_type=ConstraintType.MAX_INCREASE,
            value=50.0,
            description="Test constraint"
        )
        
        success = await engine.add_constraint("tenant1", constraint)
        assert success is True
        assert len(engine.constraints["tenant1"]) == 1
        assert engine.constraints["tenant1"][0].constraint_type == ConstraintType.MAX_INCREASE

    @pytest.mark.asyncio
    async def test_validate_price_change_max_increase(self, engine):
        """Test price validation with max increase constraint."""
        # Add constraint
        constraint = ConstraintValidator(
            constraint_type=ConstraintType.MAX_INCREASE,
            value=50.0,
            description="Max 50% increase"
        )
        await engine.add_constraint("tenant1", constraint)
        
        # Test valid price change
        is_valid, warnings, results = await engine.validate_price_change(
            "tenant1", "product1", Decimal("100"), Decimal("120"), {}
        )
        assert is_valid is True
        assert len(warnings) == 0
        
        # Test invalid price change (60% increase)
        is_valid, warnings, results = await engine.validate_price_change(
            "tenant1", "product1", Decimal("100"), Decimal("160"), {}
        )
        assert is_valid is False
        assert len(results) == 1
        assert "exceeds maximum 50%" in results[0]["message"]

    @pytest.mark.asyncio
    async def test_validate_price_change_max_decrease(self, engine):
        """Test price validation with max decrease constraint."""
        # Add constraint
        constraint = ConstraintValidator(
            constraint_type=ConstraintType.MAX_DECREASE,
            value=30.0,
            description="Max 30% decrease"
        )
        await engine.add_constraint("tenant1", constraint)
        
        # Test valid price change
        is_valid, warnings, results = await engine.validate_price_change(
            "tenant1", "product1", Decimal("100"), Decimal("80"), {}
        )
        assert is_valid is True
        
        # Test invalid price change (40% decrease)
        is_valid, warnings, results = await engine.validate_price_change(
            "tenant1", "product1", Decimal("100"), Decimal("60"), {}
        )
        assert is_valid is False
        assert "exceeds maximum 30%" in results[0]["message"]

    @pytest.mark.asyncio
    async def test_validate_price_change_min_price(self, engine):
        """Test price validation with minimum price constraint."""
        # Add constraint
        constraint = ConstraintValidator(
            constraint_type=ConstraintType.MIN_PRICE,
            value=50.0,
            description="Minimum price $50"
        )
        await engine.add_constraint("tenant1", constraint)
        
        # Test valid price
        is_valid, warnings, results = await engine.validate_price_change(
            "tenant1", "product1", Decimal("100"), Decimal("75"), {}
        )
        assert is_valid is True
        
        # Test invalid price (below minimum)
        is_valid, warnings, results = await engine.validate_price_change(
            "tenant1", "product1", Decimal("100"), Decimal("40"), {}
        )
        assert is_valid is False
        assert "below minimum" in results[0]["message"]

    @pytest.mark.asyncio
    async def test_validate_price_change_profit_margin(self, engine):
        """Test price validation with profit margin constraint."""
        # Add constraint
        constraint = ConstraintValidator(
            constraint_type=ConstraintType.PROFIT_MARGIN,
            value=10.0,
            description="Minimum 10% profit margin"
        )
        await engine.add_constraint("tenant1", constraint)
        
        # Test valid profit margin (cost=80, price=100 = 20% margin)
        context = {"cost": 80.0}
        is_valid, warnings, results = await engine.validate_price_change(
            "tenant1", "product1", Decimal("100"), Decimal("100"), context
        )
        assert is_valid is True
        
        # Test invalid profit margin (cost=95, price=100 = 5% margin)
        context = {"cost": 95.0}
        is_valid, warnings, results = await engine.validate_price_change(
            "tenant1", "product1", Decimal("100"), Decimal("100"), context
        )
        assert is_valid is False
        assert "below minimum" in results[0]["message"]

    @pytest.mark.asyncio
    async def test_inactive_constraint(self, engine):
        """Test that inactive constraints are ignored."""
        # Add inactive constraint
        constraint = ConstraintValidator(
            constraint_type=ConstraintType.MAX_INCREASE,
            value=10.0,
            description="Test",
            is_active=False
        )
        await engine.add_constraint("tenant1", constraint)
        
        # Test price change that would violate the constraint
        is_valid, warnings, results = await engine.validate_price_change(
            "tenant1", "product1", Decimal("100"), Decimal("150"), {}
        )
        assert is_valid is True  # Should pass because constraint is inactive


class TestRegulationEngine:
    """Test regulation engine functionality."""
    
    @pytest.fixture
    def engine(self):
        """Create a regulation engine for testing."""
        config = GuardrailsConfig()
        return RegulationEngine(config)

    @pytest.mark.asyncio
    async def test_add_regulation(self, engine):
        """Test adding a regulation."""
        regulation = RegulationRule(
            regulation_type=RegulationType.PRICE_GOUGING,
            jurisdiction="CA",
            description="Test regulation",
            rules={"emergency_multiplier": 1.5},
            effective_date=datetime.utcnow()
        )
        
        success = await engine.add_regulation("CA", regulation)
        assert success is True
        assert len(engine.regulations["CA"]) == 1

    @pytest.mark.asyncio
    async def test_price_gouging_regulation(self, engine):
        """Test price gouging regulation check."""
        # Add regulation
        regulation = RegulationRule(
            regulation_type=RegulationType.PRICE_GOUGING,
            jurisdiction="CA",
            description="Price gouging law",
            rules={"emergency_multiplier": 1.5},
            effective_date=datetime.utcnow() - timedelta(days=1)  # Effective yesterday
        )
        await engine.add_regulation("CA", regulation)
        
        # Test valid price change
        price_data = {"current_price": Decimal("100"), "new_price": Decimal("120")}
        is_compliant, warnings, results = await engine.check_compliance(
            "CA", {}, price_data, {}
        )
        assert is_compliant is True
        
        # Test price gouging (60% increase)
        price_data = {"current_price": Decimal("100"), "new_price": Decimal("160")}
        is_compliant, warnings, results = await engine.check_compliance(
            "CA", {}, price_data, {}
        )
        assert is_compliant is False
        assert "price gouging" in results[0]["message"]

    @pytest.mark.asyncio
    async def test_antitrust_regulation(self, engine):
        """Test antitrust regulation check."""
        # Add regulation
        regulation = RegulationRule(
            regulation_type=RegulationType.ANTITRUST,
            jurisdiction="US",
            description="Antitrust law",
            rules={"max_market_share": 0.3},
            effective_date=datetime.utcnow() - timedelta(days=1)
        )
        await engine.add_regulation("US", regulation)
        
        # Test high market share warning
        context = {"market_share": 0.4}
        price_data = {"current_price": Decimal("100"), "new_price": Decimal("110")}
        is_compliant, warnings, results = await engine.check_compliance(
            "US", {}, price_data, context
        )
        assert is_compliant is True
        assert len(warnings) == 1
        assert "antitrust scrutiny" in warnings[0]

    @pytest.mark.asyncio
    async def test_consumer_protection_regulation(self, engine):
        """Test consumer protection regulation check."""
        # Add regulation
        regulation = RegulationRule(
            regulation_type=RegulationType.CONSUMER_PROTECTION,
            jurisdiction="NY",
            description="Consumer protection",
            rules={},
            effective_date=datetime.utcnow() - timedelta(days=1)
        )
        await engine.add_regulation("NY", regulation)
        
        # Test large price increase warning
        price_data = {
            "current_price": Decimal("100"),
            "new_price": Decimal("160"),
            "original_price": Decimal("100")
        }
        is_compliant, warnings, results = await engine.check_compliance(
            "NY", {}, price_data, {}
        )
        assert is_compliant is True
        assert len(warnings) == 1
        assert "consumer notification" in warnings[0]

    @pytest.mark.asyncio
    async def test_future_regulation(self, engine):
        """Test that future regulations are ignored."""
        # Add future regulation
        regulation = RegulationRule(
            regulation_type=RegulationType.PRICE_GOUGING,
            jurisdiction="CA",
            description="Future regulation",
            rules={"emergency_multiplier": 1.1},
            effective_date=datetime.utcnow() + timedelta(days=1)  # Effective tomorrow
        )
        await engine.add_regulation("CA", regulation)
        
        # Test price change that would violate the future regulation
        price_data = {"current_price": Decimal("100"), "new_price": Decimal("120")}
        is_compliant, warnings, results = await engine.check_compliance(
            "CA", {}, price_data, {}
        )
        assert is_compliant is True  # Should pass because regulation is not yet effective


class TestMAPProtocol:
    """Test MAP protocol functionality."""
    
    @pytest.fixture
    def protocol(self):
        """Create a MAP protocol instance for testing."""
        config = GuardrailsConfig()
        return MAPProtocol(config)

    @pytest.mark.asyncio
    async def test_register_model(self, protocol):
        """Test model registration."""
        access_patterns = {"predict": {"allowed": True}, "train": {"allowed": False}}
        constraints = [
            {"parameter": "price", "type": "number", "min_value": 0, "max_value": 1000}
        ]
        
        success = await protocol.register_model("pricing_model", access_patterns, constraints)
        assert success is True
        assert "pricing_model" in protocol.access_patterns

    @pytest.mark.asyncio
    async def test_validate_request_valid(self, protocol):
        """Test valid MAP request validation."""
        # Register model
        access_patterns = {"predict": {"allowed": True}}
        constraints = [
            {"parameter": "price", "type": "number", "min_value": 0, "max_value": 1000, "required": True}
        ]
        await protocol.register_model("pricing_model", access_patterns, constraints)
        
        # Create valid request
        request = MAPRequest(
            tenant_id="tenant1",
            user_id="user1",
            model_type="pricing_model",
            operation="predict",
            parameters={"price": 100.0}
        )
        
        is_valid, errors = await protocol.validate_request(request)
        assert is_valid is True
        assert len(errors) == 0

    @pytest.mark.asyncio
    async def test_validate_request_invalid_operation(self, protocol):
        """Test MAP request validation with invalid operation."""
        # Register model
        access_patterns = {"predict": {"allowed": True}}
        await protocol.register_model("pricing_model", access_patterns, [])
        
        # Create request with invalid operation
        request = MAPRequest(
            tenant_id="tenant1",
            user_id="user1",
            model_type="pricing_model",
            operation="train",  # Not allowed
            parameters={}
        )
        
        is_valid, errors = await protocol.validate_request(request)
        assert is_valid is False
        assert len(errors) == 1
        assert "not allowed" in errors[0]

    @pytest.mark.asyncio
    async def test_validate_request_missing_parameter(self, protocol):
        """Test MAP request validation with missing required parameter."""
        # Register model with required parameter
        access_patterns = {"predict": {"allowed": True}}
        constraints = [
            {"parameter": "price", "type": "number", "required": True}
        ]
        await protocol.register_model("pricing_model", access_patterns, constraints)
        
        # Create request without required parameter
        request = MAPRequest(
            tenant_id="tenant1",
            user_id="user1",
            model_type="pricing_model",
            operation="predict",
            parameters={}  # Missing price
        )
        
        is_valid, errors = await protocol.validate_request(request)
        assert is_valid is False
        assert len(errors) == 1
        assert "missing" in errors[0]

    @pytest.mark.asyncio
    async def test_validate_request_invalid_parameter_type(self, protocol):
        """Test MAP request validation with invalid parameter type."""
        # Register model with numeric parameter
        access_patterns = {"predict": {"allowed": True}}
        constraints = [
            {"parameter": "price", "type": "number", "min_value": 0, "max_value": 1000}
        ]
        await protocol.register_model("pricing_model", access_patterns, constraints)
        
        # Create request with string parameter
        request = MAPRequest(
            tenant_id="tenant1",
            user_id="user1",
            model_type="pricing_model",
            operation="predict",
            parameters={"price": "invalid"}  # Should be number
        )
        
        is_valid, errors = await protocol.validate_request(request)
        assert is_valid is False
        assert len(errors) == 1
        assert "must be numeric" in errors[0]

    @pytest.mark.asyncio
    async def test_execute_request(self, protocol):
        """Test MAP request execution."""
        # Register model
        access_patterns = {"predict": {"allowed": True}}
        await protocol.register_model("pricing_model", access_patterns, [])
        
        # Create request
        request = MAPRequest(
            tenant_id="tenant1",
            user_id="user1",
            model_type="pricing_model",
            operation="predict",
            parameters={"price": 100.0}
        )
        
        response = await protocol.execute_request(request)
        assert response.success is True
        assert response.request_id == request.request_id


class TestGuardrailsService:
    """Test guardrails service integration."""
    
    @pytest.fixture
    def service(self):
        """Create a guardrails service for testing."""
        config = GuardrailsConfig()
        return GuardrailsService(config, None)  # No Redis for testing

    @pytest.mark.asyncio
    async def test_validate_price_change_with_constraints(self, service):
        """Test price validation with constraints."""
        # Add constraint
        constraint = ConstraintValidator(
            constraint_type=ConstraintType.MAX_INCREASE,
            value=50.0,
            description="Test constraint"
        )
        await service.constraint_engine.add_constraint("tenant1", constraint)
        
        # Test validation
        is_valid, warnings, results = await service.validate_price_change(
            "tenant1", "user1", "product1", Decimal("100"), Decimal("160"), "CA", {}
        )
        assert is_valid is False
        assert len(results) == 1

    @pytest.mark.asyncio
    async def test_validate_price_change_with_regulations(self, service):
        """Test price validation with regulations."""
        # Add regulation
        regulation = RegulationRule(
            regulation_type=RegulationType.PRICE_GOUGING,
            jurisdiction="CA",
            description="Test regulation",
            rules={"emergency_multiplier": 1.5},
            effective_date=datetime.utcnow() - timedelta(days=1)
        )
        await service.regulation_engine.add_regulation("CA", regulation)
        
        # Test validation
        is_valid, warnings, results = await service.validate_price_change(
            "tenant1", "user1", "product1", Decimal("100"), Decimal("160"), "CA", {}
        )
        assert is_valid is False
        assert len(results) == 1

    @pytest.mark.asyncio
    async def test_execute_map_request(self, service):
        """Test MAP request execution."""
        # Register model
        access_patterns = {"predict": {"allowed": True}}
        await service.map_protocol.register_model("pricing_model", access_patterns, [])
        
        # Create request
        request = MAPRequest(
            tenant_id="tenant1",
            user_id="user1",
            model_type="pricing_model",
            operation="predict",
            parameters={"price": 100.0}
        )
        
        response = await service.execute_map_request(request)
        assert response.success is True


class TestGlobalFunctions:
    """Test global service functions."""
    
    @pytest.mark.asyncio
    async def test_get_guardrails_service_singleton(self):
        """Test that get_guardrails_service returns a singleton."""
        service1 = await get_guardrails_service()
        service2 = await get_guardrails_service()
        
        assert service1 is service2

    @pytest.mark.asyncio
    async def test_close_guardrails_service(self):
        """Test closing the guardrails service."""
        service1 = await get_guardrails_service()
        await close_guardrails_service()
        service2 = await get_guardrails_service()
        
        assert service1 is not service2  # Should be a new instance


class TestAuditEvent:
    """Test audit event model."""
    
    def test_valid_audit_event(self):
        """Test creating a valid audit event."""
        event = AuditEvent(
            tenant_id="tenant1",
            user_id="user1",
            event_type=AuditEventType.PRICE_CHANGE,
            resource_type="product",
            resource_id="product1",
            action="price_update",
            details={"old_price": 100, "new_price": 110}
        )
        
        assert event.tenant_id == "tenant1"
        assert event.user_id == "user1"
        assert event.event_type == AuditEventType.PRICE_CHANGE
        assert event.resource_id == "product1"
        assert event.details["old_price"] == 100

    def test_audit_event_with_optional_fields(self):
        """Test audit event with optional fields."""
        event = AuditEvent(
            tenant_id="tenant1",
            user_id="user1",
            event_type=AuditEventType.MODEL_UPDATE,
            resource_type="model",
            action="model_training",
            details={},
            ip_address="192.168.1.1",
            user_agent="Mozilla/5.0",
            session_id="session123"
        )
        
        assert event.ip_address == "192.168.1.1"
        assert event.user_agent == "Mozilla/5.0"
        assert event.session_id == "session123"
