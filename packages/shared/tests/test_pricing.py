"""
Unit tests for pricing and usage metering system
"""

import pytest
import asyncio
from datetime import datetime, timedelta, date
from typing import Dict, List, Any
from unittest.mock import AsyncMock, MagicMock, patch

from packages.shared.pricing import (
    PricingService, PricingPlan, UsageQuota, UsageRecord, BillingRecord, UsageAlert,
    PlanType, UsageType, AlertType, get_pricing_service, close_pricing_service
)

class TestPricingService:
    """Test pricing service functionality."""
    
    @pytest.fixture
    async def pricing_service(self):
        """Create a pricing service for testing."""
        service = PricingService()
        yield service
        # Cleanup
        service.plans.clear()
        service.quotas.clear()
        service.usage_records.clear()
        service.billing_records.clear()
        service.alerts.clear()
    
    @pytest.fixture
    def sample_tenant_data(self):
        """Sample tenant data for testing."""
        return {
            "tenant_id": "test_tenant_123",
            "plan_id": "starter",
            "usage_data": [
                {"type": UsageType.SKU_COUNT, "quantity": 5000},
                {"type": UsageType.OPTIMIZATION_RUNS, "quantity": 200},
                {"type": UsageType.API_CALLS, "quantity": 50000}
            ]
        }
    
    async def test_initialize_default_plans(self, pricing_service):
        """Test that default plans are initialized."""
        plans = await pricing_service.list_plans()
        
        # Should have 4 default plans
        assert len(plans) == 4
        
        plan_ids = [plan.plan_id for plan in plans]
        assert "free" in plan_ids
        assert "starter" in plan_ids
        assert "professional" in plan_ids
        assert "enterprise" in plan_ids
        
        # Check free plan details
        free_plan = await pricing_service.get_plan("free")
        assert free_plan.plan_type == PlanType.FREE
        assert free_plan.monthly_price == 0.0
        assert free_plan.quotas["sku_count"] == 1000
        assert free_plan.quotas["optimization_runs"] == 50
    
    async def test_get_plan(self, pricing_service):
        """Test getting a specific plan."""
        plan = await pricing_service.get_plan("starter")
        assert plan is not None
        assert plan.plan_id == "starter"
        assert plan.plan_type == PlanType.STARTER
        assert plan.monthly_price == 99.0
        
        # Test non-existent plan
        non_existent = await pricing_service.get_plan("non_existent")
        assert non_existent is None
    
    async def test_create_tenant_quotas(self, pricing_service):
        """Test creating quotas for a tenant."""
        tenant_id = "test_tenant"
        plan_id = "starter"
        
        quotas = await pricing_service.create_tenant_quotas(tenant_id, plan_id)
        
        # Should create quotas for all usage types
        assert len(quotas) == 6  # sku_count, optimization_runs, api_calls, storage_gb, simulation_runs, report_generations
        
        # Check quota details
        sku_quota = next(q for q in quotas if q.usage_type == UsageType.SKU_COUNT)
        assert sku_quota.tenant_id == tenant_id
        assert sku_quota.plan_id == plan_id
        assert sku_quota.limit == 10000
        assert sku_quota.current_usage == 0
        assert sku_quota.reset_period == "monthly"
        
        # Verify quotas are stored
        stored_quotas = await pricing_service.get_tenant_quotas(tenant_id)
        assert len(stored_quotas) == 6
    
    async def test_create_tenant_quotas_invalid_plan(self, pricing_service):
        """Test creating quotas with invalid plan."""
        with pytest.raises(ValueError, match="Plan non_existent not found"):
            await pricing_service.create_tenant_quotas("test_tenant", "non_existent")
    
    async def test_get_tenant_quotas(self, pricing_service):
        """Test getting quotas for a tenant."""
        tenant_id = "test_tenant"
        await pricing_service.create_tenant_quotas(tenant_id, "starter")
        
        quotas = await pricing_service.get_tenant_quotas(tenant_id)
        assert len(quotas) == 6
        
        # Test non-existent tenant
        non_existent_quotas = await pricing_service.get_tenant_quotas("non_existent")
        assert len(non_existent_quotas) == 0
    
    async def test_get_quota(self, pricing_service):
        """Test getting a specific quota."""
        tenant_id = "test_tenant"
        await pricing_service.create_tenant_quotas(tenant_id, "starter")
        
        quota = await pricing_service.get_quota(tenant_id, UsageType.SKU_COUNT)
        assert quota is not None
        assert quota.usage_type == UsageType.SKU_COUNT
        assert quota.limit == 10000
        
        # Test non-existent quota
        non_existent = await pricing_service.get_quota("non_existent", UsageType.SKU_COUNT)
        assert non_existent is None
    
    async def test_record_usage(self, pricing_service):
        """Test recording usage."""
        tenant_id = "test_tenant"
        await pricing_service.create_tenant_quotas(tenant_id, "starter")
        
        # Record usage
        record = await pricing_service.record_usage(
            tenant_id=tenant_id,
            usage_type=UsageType.SKU_COUNT,
            quantity=1000,
            metadata={"source": "test"}
        )
        
        assert record.record_id.startswith("usage_")
        assert record.tenant_id == tenant_id
        assert record.usage_type == UsageType.SKU_COUNT
        assert record.quantity == 1000
        assert record.metadata["source"] == "test"
        
        # Check quota was updated
        quota = await pricing_service.get_quota(tenant_id, UsageType.SKU_COUNT)
        assert quota.current_usage == 1000
        
        # Verify usage record was stored
        assert len(pricing_service.usage_records) == 1
        assert pricing_service.usage_records[0].record_id == record.record_id
    
    async def test_record_usage_quota_exceeded_alert(self, pricing_service):
        """Test that quota exceeded alert is created when quota is exceeded."""
        tenant_id = "test_tenant"
        await pricing_service.create_tenant_quotas(tenant_id, "free")  # 1000 SKU limit
        
        # Record usage that exceeds quota
        await pricing_service.record_usage(
            tenant_id=tenant_id,
            usage_type=UsageType.SKU_COUNT,
            quantity=1100  # Exceeds 1000 limit
        )
        
        # Check that alert was created
        alerts = await pricing_service.get_tenant_alerts(tenant_id)
        assert len(alerts) == 1
        
        alert = alerts[0]
        assert alert.alert_type == AlertType.QUOTA_EXCEEDED
        assert alert.usage_type == UsageType.SKU_COUNT
        assert alert.current_value == 1100
        assert alert.threshold == 1000
        assert alert.severity == "high"
    
    async def test_check_quota(self, pricing_service):
        """Test quota checking."""
        tenant_id = "test_tenant"
        await pricing_service.create_tenant_quotas(tenant_id, "starter")  # 10000 SKU limit
        
        # Check quota with sufficient remaining
        has_quota, quota = await pricing_service.check_quota(
            tenant_id, UsageType.SKU_COUNT, 1000
        )
        assert has_quota is True
        assert quota is not None
        assert quota.limit == 10000
        
        # Use some quota
        await pricing_service.record_usage(tenant_id, UsageType.SKU_COUNT, 9000)
        
        # Check quota with insufficient remaining
        has_quota, quota = await pricing_service.check_quota(
            tenant_id, UsageType.SKU_COUNT, 2000  # Would exceed limit
        )
        assert has_quota is False
        assert quota is not None
        assert quota.current_usage == 9000
        
        # Check quota with exact remaining
        has_quota, quota = await pricing_service.check_quota(
            tenant_id, UsageType.SKU_COUNT, 1000  # Exactly at limit
        )
        assert has_quota is True
    
    async def test_get_usage_summary(self, pricing_service):
        """Test getting usage summary."""
        tenant_id = "test_tenant"
        await pricing_service.create_tenant_quotas(tenant_id, "starter")
        
        # Record some usage
        await pricing_service.record_usage(tenant_id, UsageType.SKU_COUNT, 1000)
        await pricing_service.record_usage(tenant_id, UsageType.OPTIMIZATION_RUNS, 50)
        await pricing_service.record_usage(tenant_id, UsageType.API_CALLS, 10000)
        
        summary = await pricing_service.get_usage_summary(tenant_id)
        
        assert summary["tenant_id"] == tenant_id
        assert "period" in summary
        assert "usage_by_type" in summary
        assert "quotas" in summary
        
        # Check usage by type
        usage_by_type = summary["usage_by_type"]
        assert usage_by_type["sku_count"] == 1000
        assert usage_by_type["optimization_runs"] == 50
        assert usage_by_type["api_calls"] == 10000
        
        # Check quota summary
        quotas = summary["quotas"]
        sku_quota = quotas["sku_count"]
        assert sku_quota["limit"] == 10000
        assert sku_quota["current_usage"] == 1000
        assert sku_quota["remaining"] == 9000
        assert sku_quota["percentage_used"] == 10.0
    
    async def test_create_usage_alert(self, pricing_service):
        """Test creating usage alerts."""
        tenant_id = "test_tenant"
        
        alert = await pricing_service.create_usage_alert(
            tenant_id=tenant_id,
            alert_type=AlertType.QUOTA_WARNING,
            usage_type=UsageType.SKU_COUNT,
            threshold=1000,
            current_value=900,
            message="Approaching SKU limit",
            severity="medium"
        )
        
        assert alert.alert_id.startswith("alert_")
        assert alert.tenant_id == tenant_id
        assert alert.alert_type == AlertType.QUOTA_WARNING
        assert alert.usage_type == UsageType.SKU_COUNT
        assert alert.threshold == 1000
        assert alert.current_value == 900
        assert alert.message == "Approaching SKU limit"
        assert alert.severity == "medium"
        assert alert.created_at is not None
        assert alert.acknowledged_at is None
        assert alert.resolved_at is None
    
    async def test_get_tenant_alerts(self, pricing_service):
        """Test getting alerts for a tenant."""
        tenant_id = "test_tenant"
        
        # Create multiple alerts
        alert1 = await pricing_service.create_usage_alert(
            tenant_id, AlertType.QUOTA_WARNING, UsageType.SKU_COUNT, 1000, 900, "Warning", "medium"
        )
        alert2 = await pricing_service.create_usage_alert(
            tenant_id, AlertType.QUOTA_EXCEEDED, UsageType.API_CALLS, 50000, 55000, "Exceeded", "high"
        )
        
        # Get all alerts
        alerts = await pricing_service.get_tenant_alerts(tenant_id)
        assert len(alerts) == 2
        
        # Get active alerts only
        active_alerts = await pricing_service.get_tenant_alerts(tenant_id, status="active")
        assert len(active_alerts) == 2
        
        # Acknowledge an alert
        await pricing_service.acknowledge_alert(alert1.alert_id)
        
        # Get acknowledged alerts
        acknowledged_alerts = await pricing_service.get_tenant_alerts(tenant_id, status="acknowledged")
        assert len(acknowledged_alerts) == 1
        assert acknowledged_alerts[0].alert_id == alert1.alert_id
    
    async def test_acknowledge_alert(self, pricing_service):
        """Test acknowledging an alert."""
        tenant_id = "test_tenant"
        
        alert = await pricing_service.create_usage_alert(
            tenant_id, AlertType.QUOTA_WARNING, UsageType.SKU_COUNT, 1000, 900, "Warning", "medium"
        )
        
        # Acknowledge alert
        success = await pricing_service.acknowledge_alert(alert.alert_id)
        assert success is True
        
        # Check alert was acknowledged
        alerts = await pricing_service.get_tenant_alerts(tenant_id)
        acknowledged_alert = next(a for a in alerts if a.alert_id == alert.alert_id)
        assert acknowledged_alert.acknowledged_at is not None
        
        # Test non-existent alert
        success = await pricing_service.acknowledge_alert("non_existent")
        assert success is False
    
    async def test_resolve_alert(self, pricing_service):
        """Test resolving an alert."""
        tenant_id = "test_tenant"
        
        alert = await pricing_service.create_usage_alert(
            tenant_id, AlertType.QUOTA_WARNING, UsageType.SKU_COUNT, 1000, 900, "Warning", "medium"
        )
        
        # Resolve alert
        success = await pricing_service.resolve_alert(alert.alert_id)
        assert success is True
        
        # Check alert was resolved
        alerts = await pricing_service.get_tenant_alerts(tenant_id)
        resolved_alert = next(a for a in alerts if a.alert_id == alert.alert_id)
        assert resolved_alert.resolved_at is not None
        
        # Test non-existent alert
        success = await pricing_service.resolve_alert("non_existent")
        assert success is False
    
    async def test_calculate_billing(self, pricing_service):
        """Test billing calculation."""
        tenant_id = "test_tenant"
        plan_id = "starter"
        
        # Create quotas and record usage
        await pricing_service.create_tenant_quotas(tenant_id, plan_id)
        await pricing_service.record_usage(tenant_id, UsageType.SKU_COUNT, 12000)  # Exceeds 10000 limit
        
        # Calculate billing
        period_start = datetime.now() - timedelta(days=30)
        period_end = datetime.now()
        
        billing = await pricing_service.calculate_billing(tenant_id, plan_id, period_start, period_end)
        
        assert billing.billing_id.startswith("bill_")
        assert billing.tenant_id == tenant_id
        assert billing.plan_id == plan_id
        assert billing.base_amount == 99.0  # Starter plan price
        assert billing.total_amount > billing.base_amount  # Should include overage
        assert billing.status == "pending"
        assert billing.created_at is not None
        assert billing.paid_at is None
    
    async def test_get_billing_history(self, pricing_service):
        """Test getting billing history."""
        tenant_id = "test_tenant"
        plan_id = "starter"
        
        # Create billing records
        await pricing_service.create_tenant_quotas(tenant_id, plan_id)
        period_start = datetime.now() - timedelta(days=30)
        period_end = datetime.now()
        
        billing1 = await pricing_service.calculate_billing(tenant_id, plan_id, period_start, period_end)
        billing2 = await pricing_service.calculate_billing(tenant_id, plan_id, period_start, period_end)
        
        # Mark one as paid
        await pricing_service.mark_billing_paid(billing1.billing_id)
        
        # Get billing history
        history = await pricing_service.get_billing_history(tenant_id)
        assert len(history) == 2
        
        # Check paid billing
        paid_billing = next(b for b in history if b.billing_id == billing1.billing_id)
        assert paid_billing.status == "paid"
        assert paid_billing.paid_at is not None
        
        # Check pending billing
        pending_billing = next(b for b in history if b.billing_id == billing2.billing_id)
        assert pending_billing.status == "pending"
        assert pending_billing.paid_at is None
    
    async def test_mark_billing_paid(self, pricing_service):
        """Test marking billing as paid."""
        tenant_id = "test_tenant"
        plan_id = "starter"
        
        await pricing_service.create_tenant_quotas(tenant_id, plan_id)
        period_start = datetime.now() - timedelta(days=30)
        period_end = datetime.now()
        
        billing = await pricing_service.calculate_billing(tenant_id, plan_id, period_start, period_end)
        
        # Mark as paid
        success = await pricing_service.mark_billing_paid(billing.billing_id)
        assert success is True
        
        # Check billing was updated
        history = await pricing_service.get_billing_history(tenant_id)
        paid_billing = next(b for b in history if b.billing_id == billing.billing_id)
        assert paid_billing.status == "paid"
        assert paid_billing.paid_at is not None
        
        # Test non-existent billing
        success = await pricing_service.mark_billing_paid("non_existent")
        assert success is False
    
    async def test_get_usage_analytics(self, pricing_service):
        """Test getting usage analytics."""
        tenant_id = "test_tenant"
        await pricing_service.create_tenant_quotas(tenant_id, "starter")
        
        # Record usage over multiple days
        base_time = datetime.now() - timedelta(days=5)
        for i in range(5):
            record_time = base_time + timedelta(days=i)
            with patch('packages.shared.pricing.datetime') as mock_datetime:
                mock_datetime.now.return_value = record_time
                await pricing_service.record_usage(tenant_id, UsageType.SKU_COUNT, 100 * (i + 1))
        
        analytics = await pricing_service.get_usage_analytics(tenant_id, days=7)
        
        assert analytics["tenant_id"] == tenant_id
        assert "period" in analytics
        assert "daily_usage" in analytics
        assert "usage_trends" in analytics
        
        # Check daily usage
        daily_usage = analytics["daily_usage"]
        assert len(daily_usage) == 5  # 5 days of usage
        
        # Check usage trends
        trends = analytics["usage_trends"]
        sku_trend = trends["sku_count"]
        assert sku_trend["total"] == 1500  # 100 + 200 + 300 + 400 + 500
        assert sku_trend["average"] == 300
        assert sku_trend["max"] == 500
        assert sku_trend["min"] == 100
        assert sku_trend["trend"] == "increasing"
    
    async def test_reset_quotas(self, pricing_service):
        """Test quota reset functionality."""
        tenant_id = "test_tenant"
        await pricing_service.create_tenant_quotas(tenant_id, "starter")
        
        # Record some usage
        await pricing_service.record_usage(tenant_id, UsageType.SKU_COUNT, 5000)
        
        # Check current usage
        quota = await pricing_service.get_quota(tenant_id, UsageType.SKU_COUNT)
        assert quota.current_usage == 5000
        
        # Reset quotas (simulate monthly reset)
        await pricing_service.reset_quotas(tenant_id)
        
        # Check usage was reset
        quota = await pricing_service.get_quota(tenant_id, UsageType.SKU_COUNT)
        assert quota.current_usage == 0
    
    async def test_get_system_usage_summary(self, pricing_service):
        """Test getting system-wide usage summary."""
        # Create multiple tenants with usage
        tenant1 = "tenant_1"
        tenant2 = "tenant_2"
        
        await pricing_service.create_tenant_quotas(tenant1, "starter")
        await pricing_service.create_tenant_quotas(tenant2, "professional")
        
        await pricing_service.record_usage(tenant1, UsageType.SKU_COUNT, 1000)
        await pricing_service.record_usage(tenant2, UsageType.SKU_COUNT, 2000)
        await pricing_service.record_usage(tenant1, UsageType.API_CALLS, 50000)
        
        # Create some billing records
        period_start = datetime.now() - timedelta(days=30)
        period_end = datetime.now()
        
        billing1 = await pricing_service.calculate_billing(tenant1, "starter", period_start, period_end)
        billing2 = await pricing_service.calculate_billing(tenant2, "professional", period_start, period_end)
        
        # Mark one as paid
        await pricing_service.mark_billing_paid(billing1.billing_id)
        
        summary = await pricing_service.get_system_usage_summary()
        
        assert summary["total_tenants"] == 2
        assert summary["total_usage_records"] == 3
        assert summary["total_billing_records"] == 2
        assert "system_usage" in summary
        assert summary["system_usage"]["sku_count"] == 3000
        assert summary["system_usage"]["api_calls"] == 50000
        assert summary["total_revenue"] > 0  # Should include paid billing
    
    async def test_global_service_singleton(self):
        """Test global service singleton behavior."""
        # Get service instances
        service1 = await get_pricing_service()
        service2 = await get_pricing_service()
        
        # Should be the same instance
        assert service1 is service2
        
        # Create some data
        await service1.create_tenant_quotas("test_tenant", "starter")
        
        # Should be accessible from both instances
        quotas1 = await service1.get_tenant_quotas("test_tenant")
        quotas2 = await service2.get_tenant_quotas("test_tenant")
        
        assert len(quotas1) == len(quotas2)
        
        # Close service
        await close_pricing_service()
        
        # Get new service instance
        service3 = await get_pricing_service()
        assert service3 is not service1  # Should be a new instance
        
        # Data should not exist in new instance
        quotas3 = await service3.get_tenant_quotas("test_tenant")
        assert len(quotas3) == 0

class TestPricingModels:
    """Test pricing data models."""
    
    def test_plan_type_enum(self):
        """Test plan type enum values."""
        assert PlanType.FREE == "free"
        assert PlanType.STARTER == "starter"
        assert PlanType.PROFESSIONAL == "professional"
        assert PlanType.ENTERPRISE == "enterprise"
        assert PlanType.CUSTOM == "custom"
    
    def test_usage_type_enum(self):
        """Test usage type enum values."""
        assert UsageType.SKU_COUNT == "sku_count"
        assert UsageType.OPTIMIZATION_RUNS == "optimization_runs"
        assert UsageType.API_CALLS == "api_calls"
        assert UsageType.STORAGE_GB == "storage_gb"
        assert UsageType.SIMULATION_RUNS == "simulation_runs"
        assert UsageType.REPORT_GENERATIONS == "report_generations"
    
    def test_alert_type_enum(self):
        """Test alert type enum values."""
        assert AlertType.QUOTA_WARNING == "quota_warning"
        assert AlertType.QUOTA_EXCEEDED == "quota_exceeded"
        assert AlertType.BILLING_WARNING == "billing_warning"
        assert AlertType.BILLING_OVERDUE == "billing_overdue"
        assert AlertType.USAGE_SPIKE == "usage_spike"
        assert AlertType.COST_THRESHOLD == "cost_threshold"
    
    def test_pricing_plan_creation(self):
        """Test pricing plan creation."""
        plan = PricingPlan(
            plan_id="test_plan",
            plan_type=PlanType.STARTER,
            name="Test Plan",
            description="Test plan for testing",
            monthly_price=99.0,
            annual_price=990.0,
            quotas={"sku_count": 10000, "api_calls": 100000},
            features=["Feature 1", "Feature 2"],
            limits={"max_team_members": 5},
            metadata={"trial_days": 14}
        )
        
        assert plan.plan_id == "test_plan"
        assert plan.plan_type == PlanType.STARTER
        assert plan.monthly_price == 99.0
        assert plan.quotas["sku_count"] == 10000
        assert len(plan.features) == 2
        assert plan.metadata["trial_days"] == 14
    
    def test_usage_quota_creation(self):
        """Test usage quota creation."""
        now = datetime.now()
        quota = UsageQuota(
            tenant_id="test_tenant",
            plan_id="starter",
            usage_type=UsageType.SKU_COUNT,
            limit=10000,
            current_usage=5000,
            reset_period="monthly",
            reset_date=now + timedelta(days=30),
            created_at=now,
            updated_at=now
        )
        
        assert quota.tenant_id == "test_tenant"
        assert quota.plan_id == "starter"
        assert quota.usage_type == UsageType.SKU_COUNT
        assert quota.limit == 10000
        assert quota.current_usage == 5000
        assert quota.reset_period == "monthly"
    
    def test_usage_record_creation(self):
        """Test usage record creation."""
        now = datetime.now()
        record = UsageRecord(
            record_id="usage_123",
            tenant_id="test_tenant",
            usage_type=UsageType.SKU_COUNT,
            quantity=1000,
            timestamp=now,
            metadata={"source": "test"}
        )
        
        assert record.record_id == "usage_123"
        assert record.tenant_id == "test_tenant"
        assert record.usage_type == UsageType.SKU_COUNT
        assert record.quantity == 1000
        assert record.metadata["source"] == "test"
    
    def test_billing_record_creation(self):
        """Test billing record creation."""
        now = datetime.now()
        billing = BillingRecord(
            billing_id="bill_123",
            tenant_id="test_tenant",
            plan_id="starter",
            period_start=now - timedelta(days=30),
            period_end=now,
            base_amount=99.0,
            usage_amount=0.0,
            overage_amount=10.0,
            total_amount=109.0,
            status="pending",
            created_at=now,
            paid_at=None
        )
        
        assert billing.billing_id == "bill_123"
        assert billing.tenant_id == "test_tenant"
        assert billing.total_amount == 109.0
        assert billing.status == "pending"
        assert billing.paid_at is None
    
    def test_usage_alert_creation(self):
        """Test usage alert creation."""
        now = datetime.now()
        alert = UsageAlert(
            alert_id="alert_123",
            tenant_id="test_tenant",
            alert_type=AlertType.QUOTA_WARNING,
            usage_type=UsageType.SKU_COUNT,
            threshold=1000,
            current_value=900,
            message="Approaching limit",
            severity="medium",
            created_at=now,
            acknowledged_at=None,
            resolved_at=None
        )
        
        assert alert.alert_id == "alert_123"
        assert alert.tenant_id == "test_tenant"
        assert alert.alert_type == AlertType.QUOTA_WARNING
        assert alert.threshold == 1000
        assert alert.current_value == 900
        assert alert.severity == "medium"
        assert alert.acknowledged_at is None
        assert alert.resolved_at is None
