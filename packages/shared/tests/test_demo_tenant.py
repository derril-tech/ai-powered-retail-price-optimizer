"""
Unit tests for demo tenant system
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Any
from unittest.mock import AsyncMock, MagicMock, patch

from packages.shared.demo_tenant import (
    DemoTenantService, DemoTenant, SandboxConnector, Runbook, OnCallConfig,
    TenantStatus, SandboxType, RunbookType, OnCallLevel,
    get_demo_tenant_service, close_demo_tenant_service
)

class TestDemoTenantService:
    """Test demo tenant service functionality."""
    
    @pytest.fixture
    async def demo_service(self):
        """Create a demo tenant service for testing."""
        service = DemoTenantService()
        yield service
        # Cleanup
        service.tenants.clear()
        service.sandbox_connectors.clear()
        service.runbooks.clear()
        service.on_call_configs.clear()
        service.incidents.clear()
    
    @pytest.fixture
    def sample_tenant_data(self):
        """Sample tenant data for testing."""
        return {
            "organization_name": "Test Organization",
            "sandbox_config": [
                {
                    "connector_id": "shopify_test",
                    "connector_type": SandboxType.SHOPIFY,
                    "config": {
                        "shop_domain": "test.myshopify.com",
                        "api_version": "2024-01",
                        "sandbox_mode": True
                    },
                    "status": "active",
                    "sync_interval": 300
                }
            ],
            "runbooks_config": [
                {
                    "runbook_id": "test_runbook",
                    "title": "Test Runbook",
                    "description": "Test runbook for testing",
                    "runbook_type": RunbookType.TROUBLESHOOTING,
                    "steps": [
                        {
                            "step": 1,
                            "title": "Test Step",
                            "description": "Test step description",
                            "commands": ["echo 'test'"],
                            "expected_output": "test"
                        }
                    ],
                    "author": "Test Author",
                    "tags": ["test", "debug"]
                }
            ],
            "on_call_config": {
                "primary_contact": {
                    "name": "Test Contact",
                    "email": "test@example.com"
                },
                "escalation_policy": [
                    {
                        "level": OnCallLevel.P1,
                        "description": "Critical",
                        "response_time": 5,
                        "contacts": [
                            {"name": "Primary", "email": "primary@example.com"}
                        ]
                    }
                ],
                "notification_channels": [
                    {"type": "email", "config": {"addresses": ["test@example.com"]}}
                ],
                "business_hours": {
                    "timezone": "UTC",
                    "start_time": "09:00",
                    "end_time": "17:00",
                    "days": ["monday", "tuesday", "wednesday", "thursday", "friday"]
                },
                "auto_escalation": True,
                "response_time_sla": {
                    "p1": 5,
                    "p2": 15,
                    "p3": 60,
                    "p4": 240
                }
            }
        }
    
    async def test_create_demo_tenant(self, demo_service, sample_tenant_data):
        """Test creating a demo tenant."""
        tenant = await demo_service.create_demo_tenant(
            organization_name=sample_tenant_data["organization_name"],
            sandbox_config=sample_tenant_data["sandbox_config"],
            runbooks_config=sample_tenant_data["runbooks_config"],
            on_call_config=sample_tenant_data["on_call_config"]
        )
        
        assert tenant.tenant_id.startswith("demo_")
        assert tenant.organization_name == sample_tenant_data["organization_name"]
        assert tenant.status == TenantStatus.ACTIVE
        assert tenant.created_at is not None
        assert len(tenant.sandbox_connectors) == 1
        assert len(tenant.runbooks) == 1
        assert tenant.on_call_config is not None
        assert tenant.usage_limits is not None
        assert tenant.metadata["demo_tenant"] is True
        
        # Verify tenant is stored
        assert tenant.tenant_id in demo_service.tenants
        assert demo_service.tenants[tenant.tenant_id] == tenant
    
    async def test_create_demo_tenant_with_defaults(self, demo_service):
        """Test creating a demo tenant with default configuration."""
        tenant = await demo_service.create_demo_tenant("Default Organization")
        
        assert tenant.tenant_id.startswith("demo_")
        assert tenant.organization_name == "Default Organization"
        assert tenant.status == TenantStatus.ACTIVE
        
        # Should have default sandbox connectors
        assert len(tenant.sandbox_connectors) >= 2  # Shopify and WooCommerce
        
        # Should have default runbooks
        assert len(tenant.runbooks) >= 2  # Onboarding and troubleshooting
        
        # Should have default on-call config
        assert tenant.on_call_config is not None
        assert "escalation_policy" in tenant.on_call_config
        assert "notification_channels" in tenant.on_call_config
    
    async def test_get_tenant(self, demo_service, sample_tenant_data):
        """Test getting a tenant by ID."""
        tenant = await demo_service.create_demo_tenant(
            organization_name=sample_tenant_data["organization_name"]
        )
        
        retrieved_tenant = await demo_service.get_tenant(tenant.tenant_id)
        assert retrieved_tenant is not None
        assert retrieved_tenant.tenant_id == tenant.tenant_id
        assert retrieved_tenant.organization_name == tenant.organization_name
        
        # Test non-existent tenant
        non_existent = await demo_service.get_tenant("non_existent")
        assert non_existent is None
    
    async def test_list_tenants(self, demo_service):
        """Test listing all tenants."""
        # Create multiple tenants
        tenant1 = await demo_service.create_demo_tenant("Organization 1")
        tenant2 = await demo_service.create_demo_tenant("Organization 2")
        tenant3 = await demo_service.create_demo_tenant("Organization 3")
        
        tenants = await demo_service.list_tenants()
        assert len(tenants) == 3
        
        tenant_ids = [t.tenant_id for t in tenants]
        assert tenant1.tenant_id in tenant_ids
        assert tenant2.tenant_id in tenant_ids
        assert tenant3.tenant_id in tenant_ids
    
    async def test_update_tenant_status(self, demo_service):
        """Test updating tenant status."""
        tenant = await demo_service.create_demo_tenant("Test Organization")
        
        # Update to suspended
        success = await demo_service.update_tenant_status(tenant.tenant_id, TenantStatus.SUSPENDED)
        assert success is True
        
        updated_tenant = await demo_service.get_tenant(tenant.tenant_id)
        assert updated_tenant.status == TenantStatus.SUSPENDED
        
        # Update to maintenance
        success = await demo_service.update_tenant_status(tenant.tenant_id, TenantStatus.MAINTENANCE)
        assert success is True
        
        updated_tenant = await demo_service.get_tenant(tenant.tenant_id)
        assert updated_tenant.status == TenantStatus.MAINTENANCE
        
        # Test non-existent tenant
        success = await demo_service.update_tenant_status("non_existent", TenantStatus.ACTIVE)
        assert success is False
    
    async def test_get_connectors(self, demo_service, sample_tenant_data):
        """Test getting connectors for a tenant."""
        tenant = await demo_service.create_demo_tenant(
            organization_name=sample_tenant_data["organization_name"],
            sandbox_config=sample_tenant_data["sandbox_config"]
        )
        
        connectors = await demo_service.get_connectors(tenant.tenant_id)
        assert len(connectors) == 1
        
        connector = connectors[0]
        assert connector.connector_id == "shopify_test"
        assert connector.connector_type == SandboxType.SHOPIFY
        assert connector.tenant_id == tenant.tenant_id
        assert connector.status == "active"
        assert connector.sync_interval == 300
        
        # Test non-existent tenant
        connectors = await demo_service.get_connectors("non_existent")
        assert len(connectors) == 0
    
    async def test_get_runbooks(self, demo_service, sample_tenant_data):
        """Test getting runbooks for a tenant."""
        tenant = await demo_service.create_demo_tenant(
            organization_name=sample_tenant_data["organization_name"],
            runbooks_config=sample_tenant_data["runbooks_config"]
        )
        
        runbooks = await demo_service.get_runbooks(tenant.tenant_id)
        assert len(runbooks) == 1
        
        runbook = runbooks[0]
        assert runbook.runbook_id == "test_runbook"
        assert runbook.title == "Test Runbook"
        assert runbook.runbook_type == RunbookType.TROUBLESHOOTING
        assert runbook.tenant_id == tenant.tenant_id
        assert len(runbook.steps) == 1
        assert runbook.author == "Test Author"
        assert "test" in runbook.tags
        
        # Test non-existent tenant
        runbooks = await demo_service.get_runbooks("non_existent")
        assert len(runbooks) == 0
    
    async def test_get_on_call_config(self, demo_service, sample_tenant_data):
        """Test getting on-call configuration for a tenant."""
        tenant = await demo_service.create_demo_tenant(
            organization_name=sample_tenant_data["organization_name"],
            on_call_config=sample_tenant_data["on_call_config"]
        )
        
        on_call_config = await demo_service.get_on_call_config(tenant.tenant_id)
        assert on_call_config is not None
        assert on_call_config.tenant_id == tenant.tenant_id
        assert on_call_config.primary_contact["name"] == "Test Contact"
        assert len(on_call_config.escalation_policy) == 1
        assert on_call_config.auto_escalation is True
        
        # Test non-existent tenant
        on_call_config = await demo_service.get_on_call_config("non_existent")
        assert on_call_config is None
    
    async def test_create_incident(self, demo_service):
        """Test creating an incident."""
        tenant = await demo_service.create_demo_tenant("Test Organization")
        
        incident = await demo_service.create_incident(
            tenant_id=tenant.tenant_id,
            level=OnCallLevel.P1,
            title="Test Incident",
            description="Test incident description"
        )
        
        assert incident["incident_id"].startswith("inc_")
        assert incident["tenant_id"] == tenant.tenant_id
        assert incident["level"] == OnCallLevel.P1
        assert incident["title"] == "Test Incident"
        assert incident["status"] == "open"
        assert incident["created_at"] is not None
        
        # Verify incident is stored
        assert len(demo_service.incidents) == 1
        assert demo_service.incidents[0]["incident_id"] == incident["incident_id"]
    
    async def test_execute_runbook(self, demo_service, sample_tenant_data):
        """Test executing a runbook."""
        tenant = await demo_service.create_demo_tenant(
            organization_name=sample_tenant_data["organization_name"],
            runbooks_config=sample_tenant_data["runbooks_config"]
        )
        
        result = await demo_service.execute_runbook(
            runbook_id="test_runbook",
            tenant_id=tenant.tenant_id,
            parameters={"test_param": "test_value"}
        )
        
        assert result["execution_id"].startswith("exec_")
        assert result["runbook_id"] == "test_runbook"
        assert result["tenant_id"] == tenant.tenant_id
        assert result["status"] == "completed"
        assert result["started_at"] is not None
        assert result["completed_at"] is not None
        assert len(result["steps_completed"]) == 1
        
        step_result = result["steps_completed"][0]
        assert step_result["step"] == 1
        assert step_result["title"] == "Test Step"
        assert step_result["status"] == "completed"
        assert step_result["output"] is not None
    
    async def test_execute_runbook_not_found(self, demo_service):
        """Test executing a non-existent runbook."""
        tenant = await demo_service.create_demo_tenant("Test Organization")
        
        with pytest.raises(ValueError, match="Runbook non_existent not found"):
            await demo_service.execute_runbook(
                runbook_id="non_existent",
                tenant_id=tenant.tenant_id
            )
    
    async def test_get_tenant_health(self, demo_service):
        """Test getting tenant health status."""
        tenant = await demo_service.create_demo_tenant("Test Organization")
        
        health = await demo_service.get_tenant_health(tenant.tenant_id)
        
        assert health["tenant_id"] == tenant.tenant_id
        assert health["status"] == "active"
        assert health["overall_health"] in ["healthy", "degraded"]
        assert "connectors" in health
        assert health["recent_incidents"] == 0
        assert health["open_incidents"] == 0
        assert health["last_updated"] is not None
        
        # Test non-existent tenant
        health = await demo_service.get_tenant_health("non_existent")
        assert health["status"] == "not_found"
    
    async def test_connector_sync_simulation(self, demo_service):
        """Test connector sync simulation."""
        tenant = await demo_service.create_demo_tenant("Test Organization")
        connectors = await demo_service.get_connectors(tenant.tenant_id)
        
        # Get the first connector
        connector = connectors[0]
        assert connector.last_sync is None
        
        # Simulate sync
        await demo_service._sync_connector(connector)
        
        # Verify sync was recorded
        assert connector.last_sync is not None
        assert isinstance(connector.last_sync, datetime)
    
    async def test_on_call_notification_simulation(self, demo_service):
        """Test on-call notification simulation."""
        tenant = await demo_service.create_demo_tenant("Test Organization")
        
        # Create an incident
        incident = await demo_service.create_incident(
            tenant_id=tenant.tenant_id,
            level=OnCallLevel.P1,
            title="Test Critical Incident",
            description="Test critical incident description"
        )
        
        # Verify incident was created
        assert incident["level"] == OnCallLevel.P1
        assert incident["status"] == "open"
        
        # Check that notifications would be sent (simulated)
        on_call_config = await demo_service.get_on_call_config(tenant.tenant_id)
        assert on_call_config is not None
        
        # Find P1 escalation policy
        p1_escalation = next(
            (e for e in on_call_config.escalation_policy if e["level"] == OnCallLevel.P1),
            None
        )
        assert p1_escalation is not None
        assert p1_escalation["response_time"] == 5  # 5 minutes
    
    async def test_tenant_health_with_incidents(self, demo_service):
        """Test tenant health with incidents."""
        tenant = await demo_service.create_demo_tenant("Test Organization")
        
        # Create a critical incident
        await demo_service.create_incident(
            tenant_id=tenant.tenant_id,
            level=OnCallLevel.P1,
            title="Critical Incident",
            description="Critical incident description"
        )
        
        health = await demo_service.get_tenant_health(tenant.tenant_id)
        
        assert health["recent_incidents"] == 1
        assert health["open_incidents"] == 1
        
        # With critical incident, health should be degraded
        assert health["overall_health"] == "degraded"
    
    async def test_tenant_health_with_connector_issues(self, demo_service):
        """Test tenant health with connector issues."""
        tenant = await demo_service.create_demo_tenant("Test Organization")
        connectors = await demo_service.get_connectors(tenant.tenant_id)
        
        # Simulate connector going offline
        connector = connectors[0]
        connector.status = "inactive"
        
        health = await demo_service.get_tenant_health(tenant.tenant_id)
        
        # With inactive connector, health should be degraded
        assert health["overall_health"] == "degraded"
        
        # Check connector health details
        connector_health = next(
            (c for c in health["connectors"] if c["connector_id"] == connector.connector_id),
            None
        )
        assert connector_health is not None
        assert connector_health["healthy"] is False
    
    async def test_runbook_step_execution_with_parameters(self, demo_service, sample_tenant_data):
        """Test runbook step execution with parameters."""
        tenant = await demo_service.create_demo_tenant(
            organization_name=sample_tenant_data["organization_name"],
            runbooks_config=sample_tenant_data["runbooks_config"]
        )
        
        # Create a runbook with parameterized commands
        runbook_config = {
            "runbook_id": "param_test_runbook",
            "title": "Parameter Test Runbook",
            "description": "Test runbook with parameters",
            "runbook_type": RunbookType.TROUBLESHOOTING,
            "steps": [
                {
                    "step": 1,
                    "title": "Parameterized Step",
                    "description": "Step with parameters",
                    "commands": [
                        "echo 'Tenant: {tenant_id}'",
                        "echo 'Param: {test_param}'"
                    ],
                    "expected_output": "Parameters processed"
                }
            ],
            "author": "Test Author",
            "tags": ["test", "parameters"]
        }
        
        await demo_service._create_runbook(tenant.tenant_id, runbook_config)
        
        # Execute with parameters
        result = await demo_service.execute_runbook(
            runbook_id="param_test_runbook",
            tenant_id=tenant.tenant_id,
            parameters={"test_param": "test_value"}
        )
        
        assert result["status"] == "completed"
        step_result = result["steps_completed"][0]
        assert step_result["status"] == "completed"
        
        # Verify parameters were substituted
        output = step_result["output"]
        assert f"Tenant: {tenant.tenant_id}" in output
        assert "Param: test_value" in output
    
    async def test_global_service_singleton(self):
        """Test global service singleton behavior."""
        # Get service instances
        service1 = await get_demo_tenant_service()
        service2 = await get_demo_tenant_service()
        
        # Should be the same instance
        assert service1 is service2
        
        # Create a tenant
        tenant = await service1.create_demo_tenant("Test Organization")
        
        # Should be accessible from both instances
        tenant1 = await service1.get_tenant(tenant.tenant_id)
        tenant2 = await service2.get_tenant(tenant.tenant_id)
        
        assert tenant1 is not None
        assert tenant2 is not None
        assert tenant1.tenant_id == tenant2.tenant_id
        
        # Close service
        await close_demo_tenant_service()
        
        # Get new service instance
        service3 = await get_demo_tenant_service()
        assert service3 is not service1  # Should be a new instance
        
        # Tenant should not exist in new instance
        tenant3 = await service3.get_tenant(tenant.tenant_id)
        assert tenant3 is None

class TestDemoTenantModels:
    """Test demo tenant data models."""
    
    def test_tenant_status_enum(self):
        """Test tenant status enum values."""
        assert TenantStatus.ACTIVE == "active"
        assert TenantStatus.SUSPENDED == "suspended"
        assert TenantStatus.MAINTENANCE == "maintenance"
        assert TenantStatus.DELETED == "deleted"
    
    def test_sandbox_type_enum(self):
        """Test sandbox type enum values."""
        assert SandboxType.SHOPIFY == "shopify"
        assert SandboxType.WOOCOMMERCE == "woocommerce"
        assert SandboxType.MAGENTO == "magento"
        assert SandboxType.BIGCOMMERCE == "bigcommerce"
        assert SandboxType.CUSTOM == "custom"
    
    def test_runbook_type_enum(self):
        """Test runbook type enum values."""
        assert RunbookType.INCIDENT_RESPONSE == "incident_response"
        assert RunbookType.DEPLOYMENT == "deployment"
        assert RunbookType.MAINTENANCE == "maintenance"
        assert RunbookType.TROUBLESHOOTING == "troubleshooting"
        assert RunbookType.ONBOARDING == "onboarding"
    
    def test_on_call_level_enum(self):
        """Test on-call level enum values."""
        assert OnCallLevel.P1 == "p1"
        assert OnCallLevel.P2 == "p2"
        assert OnCallLevel.P3 == "p3"
        assert OnCallLevel.P4 == "p4"
    
    def test_sandbox_connector_creation(self):
        """Test sandbox connector creation."""
        connector = SandboxConnector(
            connector_id="test_connector",
            tenant_id="test_tenant",
            connector_type=SandboxType.SHOPIFY,
            config={"shop_domain": "test.myshopify.com"},
            status="active",
            last_sync=None,
            sync_interval=300,
            metadata={"sandbox": True}
        )
        
        assert connector.connector_id == "test_connector"
        assert connector.tenant_id == "test_tenant"
        assert connector.connector_type == SandboxType.SHOPIFY
        assert connector.config["shop_domain"] == "test.myshopify.com"
        assert connector.status == "active"
        assert connector.sync_interval == 300
        assert connector.metadata["sandbox"] is True
    
    def test_runbook_creation(self):
        """Test runbook creation."""
        runbook = Runbook(
            runbook_id="test_runbook",
            tenant_id="test_tenant",
            title="Test Runbook",
            description="Test description",
            runbook_type=RunbookType.TROUBLESHOOTING,
            steps=[{"step": 1, "title": "Test Step"}],
            created_at=datetime.now(),
            updated_at=datetime.now(),
            author="Test Author",
            tags=["test", "debug"]
        )
        
        assert runbook.runbook_id == "test_runbook"
        assert runbook.tenant_id == "test_tenant"
        assert runbook.title == "Test Runbook"
        assert runbook.runbook_type == RunbookType.TROUBLESHOOTING
        assert len(runbook.steps) == 1
        assert runbook.author == "Test Author"
        assert "test" in runbook.tags
    
    def test_on_call_config_creation(self):
        """Test on-call configuration creation."""
        config = OnCallConfig(
            tenant_id="test_tenant",
            primary_contact={"name": "Test Contact", "email": "test@example.com"},
            escalation_policy=[{"level": "p1", "response_time": 5}],
            notification_channels=[{"type": "email"}],
            business_hours={"timezone": "UTC"},
            auto_escalation=True,
            response_time_sla={"p1": 5, "p2": 15}
        )
        
        assert config.tenant_id == "test_tenant"
        assert config.primary_contact["name"] == "Test Contact"
        assert len(config.escalation_policy) == 1
        assert len(config.notification_channels) == 1
        assert config.auto_escalation is True
        assert config.response_time_sla["p1"] == 5
