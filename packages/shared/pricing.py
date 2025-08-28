"""
Pricing and usage metering system with quotas, limits, and alerts
"""

import asyncio
import json
import uuid
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from enum import Enum
import logging

logger = logging.getLogger(__name__)

class PlanType(str, Enum):
    """Subscription plan types."""
    FREE = "free"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"
    CUSTOM = "custom"

class UsageType(str, Enum):
    """Usage types for metering."""
    SKU_COUNT = "sku_count"
    OPTIMIZATION_RUNS = "optimization_runs"
    API_CALLS = "api_calls"
    STORAGE_GB = "storage_gb"
    SIMULATION_RUNS = "simulation_runs"
    REPORT_GENERATIONS = "report_generations"

class AlertType(str, Enum):
    """Alert types for usage monitoring."""
    QUOTA_WARNING = "quota_warning"
    QUOTA_EXCEEDED = "quota_exceeded"
    BILLING_WARNING = "billing_warning"
    BILLING_OVERDUE = "billing_overdue"
    USAGE_SPIKE = "usage_spike"
    COST_THRESHOLD = "cost_threshold"

@dataclass
class PricingPlan:
    """Pricing plan configuration."""
    plan_id: str
    plan_type: PlanType
    name: str
    description: str
    monthly_price: float
    annual_price: float
    quotas: Dict[str, int]
    features: List[str]
    limits: Dict[str, Any]
    metadata: Dict[str, Any]

@dataclass
class UsageQuota:
    """Usage quota configuration."""
    tenant_id: str
    plan_id: str
    usage_type: UsageType
    limit: int
    current_usage: int
    reset_period: str  # daily, weekly, monthly
    reset_date: datetime
    created_at: datetime
    updated_at: datetime

@dataclass
class UsageRecord:
    """Usage record for tracking."""
    record_id: str
    tenant_id: str
    usage_type: UsageType
    quantity: int
    timestamp: datetime
    metadata: Dict[str, Any]

@dataclass
class BillingRecord:
    """Billing record for charges."""
    billing_id: str
    tenant_id: str
    plan_id: str
    period_start: datetime
    period_end: datetime
    base_amount: float
    usage_amount: float
    overage_amount: float
    total_amount: float
    status: str  # pending, paid, overdue, cancelled
    created_at: datetime
    paid_at: Optional[datetime]

@dataclass
class UsageAlert:
    """Usage alert configuration."""
    alert_id: str
    tenant_id: str
    alert_type: AlertType
    usage_type: UsageType
    threshold: float
    current_value: float
    message: str
    severity: str  # low, medium, high, critical
    created_at: datetime
    acknowledged_at: Optional[datetime]
    resolved_at: Optional[datetime]

class PricingService:
    """Service for managing pricing plans and usage."""
    
    def __init__(self):
        self.plans: Dict[str, PricingPlan] = {}
        self.quotas: Dict[str, UsageQuota] = {}
        self.usage_records: List[UsageRecord] = []
        self.billing_records: List[BillingRecord] = []
        self.alerts: List[UsageAlert] = []
        
        # Initialize default plans
        self._initialize_default_plans()
    
    def _initialize_default_plans(self):
        """Initialize default pricing plans."""
        default_plans = [
            PricingPlan(
                plan_id="free",
                plan_type=PlanType.FREE,
                name="Free",
                description="Free tier for small businesses",
                monthly_price=0.0,
                annual_price=0.0,
                quotas={
                    "sku_count": 1000,
                    "optimization_runs": 50,
                    "api_calls": 10000,
                    "storage_gb": 10,
                    "simulation_runs": 20,
                    "report_generations": 10
                },
                features=[
                    "Basic price optimization",
                    "Standard reports",
                    "Email support"
                ],
                limits={
                    "max_concurrent_optimizations": 2,
                    "max_historical_data_days": 30,
                    "max_team_members": 1
                },
                metadata={"trial_days": 0}
            ),
            PricingPlan(
                plan_id="starter",
                plan_type=PlanType.STARTER,
                name="Starter",
                description="Perfect for growing businesses",
                monthly_price=99.0,
                annual_price=990.0,
                quotas={
                    "sku_count": 10000,
                    "optimization_runs": 500,
                    "api_calls": 100000,
                    "storage_gb": 100,
                    "simulation_runs": 200,
                    "report_generations": 100
                },
                features=[
                    "Advanced price optimization",
                    "Custom reports",
                    "Priority support",
                    "Data export"
                ],
                limits={
                    "max_concurrent_optimizations": 5,
                    "max_historical_data_days": 90,
                    "max_team_members": 5
                },
                metadata={"trial_days": 14}
            ),
            PricingPlan(
                plan_id="professional",
                plan_type=PlanType.PROFESSIONAL,
                name="Professional",
                description="For established businesses",
                monthly_price=299.0,
                annual_price=2990.0,
                quotas={
                    "sku_count": 50000,
                    "optimization_runs": 2000,
                    "api_calls": 500000,
                    "storage_gb": 500,
                    "simulation_runs": 1000,
                    "report_generations": 500
                },
                features=[
                    "Advanced optimization algorithms",
                    "Custom integrations",
                    "Dedicated support",
                    "Advanced analytics",
                    "White-label reports"
                ],
                limits={
                    "max_concurrent_optimizations": 20,
                    "max_historical_data_days": 365,
                    "max_team_members": 20
                },
                metadata={"trial_days": 30}
            ),
            PricingPlan(
                plan_id="enterprise",
                plan_type=PlanType.ENTERPRISE,
                name="Enterprise",
                description="For large enterprises",
                monthly_price=999.0,
                annual_price=9990.0,
                quotas={
                    "sku_count": 1000000,
                    "optimization_runs": 10000,
                    "api_calls": 5000000,
                    "storage_gb": 5000,
                    "simulation_runs": 5000,
                    "report_generations": 2000
                },
                features=[
                    "Custom AI models",
                    "SLA guarantees",
                    "Dedicated account manager",
                    "Custom integrations",
                    "Advanced security",
                    "On-premise deployment"
                ],
                limits={
                    "max_concurrent_optimizations": 100,
                    "max_historical_data_days": 1095,  # 3 years
                    "max_team_members": 100
                },
                metadata={"trial_days": 60, "custom_pricing": True}
            )
        ]
        
        for plan in default_plans:
            self.plans[plan.plan_id] = plan
    
    async def get_plan(self, plan_id: str) -> Optional[PricingPlan]:
        """Get a pricing plan by ID."""
        return self.plans.get(plan_id)
    
    async def list_plans(self) -> List[PricingPlan]:
        """List all pricing plans."""
        return list(self.plans.values())
    
    async def create_tenant_quotas(self, tenant_id: str, plan_id: str) -> List[UsageQuota]:
        """Create usage quotas for a tenant based on their plan."""
        plan = await self.get_plan(plan_id)
        if not plan:
            raise ValueError(f"Plan {plan_id} not found")
        
        quotas = []
        now = datetime.now()
        
        for usage_type, limit in plan.quotas.items():
            quota = UsageQuota(
                tenant_id=tenant_id,
                plan_id=plan_id,
                usage_type=UsageType(usage_type),
                limit=limit,
                current_usage=0,
                reset_period="monthly",
                reset_date=now.replace(day=1) + timedelta(days=32),
                created_at=now,
                updated_at=now
            )
            
            quota_key = f"{tenant_id}:{usage_type}"
            self.quotas[quota_key] = quota
            quotas.append(quota)
        
        logger.info(f"Created quotas for tenant {tenant_id} on plan {plan_id}")
        return quotas
    
    async def get_tenant_quotas(self, tenant_id: str) -> List[UsageQuota]:
        """Get all quotas for a tenant."""
        return [
            quota for quota in self.quotas.values()
            if quota.tenant_id == tenant_id
        ]
    
    async def get_quota(self, tenant_id: str, usage_type: UsageType) -> Optional[UsageQuota]:
        """Get a specific quota for a tenant."""
        quota_key = f"{tenant_id}:{usage_type.value}"
        return self.quotas.get(quota_key)
    
    async def record_usage(self, tenant_id: str, usage_type: UsageType, 
                          quantity: int, metadata: Dict[str, Any] = None) -> UsageRecord:
        """Record usage for a tenant."""
        # Create usage record
        record = UsageRecord(
            record_id=f"usage_{uuid.uuid4().hex[:8]}",
            tenant_id=tenant_id,
            usage_type=usage_type,
            quantity=quantity,
            timestamp=datetime.now(),
            metadata=metadata or {}
        )
        
        self.usage_records.append(record)
        
        # Update quota
        quota = await self.get_quota(tenant_id, usage_type)
        if quota:
            quota.current_usage += quantity
            quota.updated_at = datetime.now()
            
            # Check if quota is exceeded
            if quota.current_usage > quota.limit:
                await self._create_quota_exceeded_alert(tenant_id, usage_type, quota)
        
        logger.info(f"Recorded usage: {tenant_id} {usage_type.value} +{quantity}")
        return record
    
    async def check_quota(self, tenant_id: str, usage_type: UsageType, 
                         required_quantity: int = 1) -> Tuple[bool, Optional[UsageQuota]]:
        """Check if a tenant has sufficient quota for an operation."""
        quota = await self.get_quota(tenant_id, usage_type)
        if not quota:
            return False, None
        
        # Check if quota would be exceeded
        if quota.current_usage + required_quantity > quota.limit:
            return False, quota
        
        return True, quota
    
    async def get_usage_summary(self, tenant_id: str, 
                              start_date: Optional[datetime] = None,
                              end_date: Optional[datetime] = None) -> Dict[str, Any]:
        """Get usage summary for a tenant."""
        if not start_date:
            start_date = datetime.now() - timedelta(days=30)
        if not end_date:
            end_date = datetime.now()
        
        # Filter usage records by date range
        records = [
            record for record in self.usage_records
            if record.tenant_id == tenant_id and
            start_date <= record.timestamp <= end_date
        ]
        
        # Group by usage type
        usage_by_type = {}
        for record in records:
            usage_type = record.usage_type.value
            if usage_type not in usage_by_type:
                usage_by_type[usage_type] = 0
            usage_by_type[usage_type] += record.quantity
        
        # Get current quotas
        quotas = await self.get_tenant_quotas(tenant_id)
        quota_summary = {}
        for quota in quotas:
            usage_type = quota.usage_type.value
            quota_summary[usage_type] = {
                "limit": quota.limit,
                "current_usage": quota.current_usage,
                "remaining": max(0, quota.limit - quota.current_usage),
                "percentage_used": (quota.current_usage / quota.limit) * 100
            }
        
        return {
            "tenant_id": tenant_id,
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat()
            },
            "usage_by_type": usage_by_type,
            "quotas": quota_summary,
            "total_records": len(records)
        }
    
    async def _create_quota_exceeded_alert(self, tenant_id: str, usage_type: UsageType, 
                                         quota: UsageQuota):
        """Create a quota exceeded alert."""
        alert = UsageAlert(
            alert_id=f"alert_{uuid.uuid4().hex[:8]}",
            tenant_id=tenant_id,
            alert_type=AlertType.QUOTA_EXCEEDED,
            usage_type=usage_type,
            threshold=quota.limit,
            current_value=quota.current_usage,
            message=f"Quota exceeded for {usage_type.value}: {quota.current_usage}/{quota.limit}",
            severity="high",
            created_at=datetime.now(),
            acknowledged_at=None,
            resolved_at=None
        )
        
        self.alerts.append(alert)
        logger.warning(f"Quota exceeded alert created: {alert.alert_id}")
    
    async def create_usage_alert(self, tenant_id: str, alert_type: AlertType,
                               usage_type: UsageType, threshold: float,
                               current_value: float, message: str,
                               severity: str = "medium") -> UsageAlert:
        """Create a usage alert."""
        alert = UsageAlert(
            alert_id=f"alert_{uuid.uuid4().hex[:8]}",
            tenant_id=tenant_id,
            alert_type=alert_type,
            usage_type=usage_type,
            threshold=threshold,
            current_value=current_value,
            message=message,
            severity=severity,
            created_at=datetime.now(),
            acknowledged_at=None,
            resolved_at=None
        )
        
        self.alerts.append(alert)
        logger.info(f"Usage alert created: {alert.alert_id}")
        return alert
    
    async def get_tenant_alerts(self, tenant_id: str, 
                              status: Optional[str] = None) -> List[UsageAlert]:
        """Get alerts for a tenant."""
        alerts = [
            alert for alert in self.alerts
            if alert.tenant_id == tenant_id
        ]
        
        if status:
            if status == "active":
                alerts = [a for a in alerts if a.resolved_at is None]
            elif status == "resolved":
                alerts = [a for a in alerts if a.resolved_at is not None]
            elif status == "acknowledged":
                alerts = [a for a in alerts if a.acknowledged_at is not None and a.resolved_at is None]
        
        return sorted(alerts, key=lambda x: x.created_at, reverse=True)
    
    async def acknowledge_alert(self, alert_id: str) -> bool:
        """Acknowledge an alert."""
        alert = next((a for a in self.alerts if a.alert_id == alert_id), None)
        if not alert:
            return False
        
        alert.acknowledged_at = datetime.now()
        logger.info(f"Alert acknowledged: {alert_id}")
        return True
    
    async def resolve_alert(self, alert_id: str) -> bool:
        """Resolve an alert."""
        alert = next((a for a in self.alerts if a.alert_id == alert_id), None)
        if not alert:
            return False
        
        alert.resolved_at = datetime.now()
        logger.info(f"Alert resolved: {alert_id}")
        return True
    
    async def calculate_billing(self, tenant_id: str, plan_id: str,
                              period_start: datetime, period_end: datetime) -> BillingRecord:
        """Calculate billing for a tenant."""
        plan = await self.get_plan(plan_id)
        if not plan:
            raise ValueError(f"Plan {plan_id} not found")
        
        # Get usage for the period
        usage_summary = await self.get_usage_summary(tenant_id, period_start, period_end)
        
        # Calculate base amount
        base_amount = plan.monthly_price
        
        # Calculate usage overages
        usage_amount = 0.0
        overage_amount = 0.0
        
        for usage_type, usage in usage_summary["usage_by_type"].items():
            quota = await self.get_quota(tenant_id, UsageType(usage_type))
            if quota and usage > quota.limit:
                overage = usage - quota.limit
                # Calculate overage cost (example: 10% of base price per 1000 units over)
                overage_rate = base_amount * 0.1 / 1000
                overage_amount += overage * overage_rate
        
        total_amount = base_amount + usage_amount + overage_amount
        
        # Create billing record
        billing = BillingRecord(
            billing_id=f"bill_{uuid.uuid4().hex[:8]}",
            tenant_id=tenant_id,
            plan_id=plan_id,
            period_start=period_start,
            period_end=period_end,
            base_amount=base_amount,
            usage_amount=usage_amount,
            overage_amount=overage_amount,
            total_amount=total_amount,
            status="pending",
            created_at=datetime.now(),
            paid_at=None
        )
        
        self.billing_records.append(billing)
        logger.info(f"Billing calculated for {tenant_id}: ${total_amount:.2f}")
        
        return billing
    
    async def get_billing_history(self, tenant_id: str) -> List[BillingRecord]:
        """Get billing history for a tenant."""
        return [
            billing for billing in self.billing_records
            if billing.tenant_id == tenant_id
        ]
    
    async def mark_billing_paid(self, billing_id: str) -> bool:
        """Mark a billing record as paid."""
        billing = next((b for b in self.billing_records if b.billing_id == billing_id), None)
        if not billing:
            return False
        
        billing.status = "paid"
        billing.paid_at = datetime.now()
        logger.info(f"Billing marked as paid: {billing_id}")
        return True
    
    async def get_usage_analytics(self, tenant_id: str, 
                                days: int = 30) -> Dict[str, Any]:
        """Get detailed usage analytics for a tenant."""
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        # Get usage records
        records = [
            record for record in self.usage_records
            if record.tenant_id == tenant_id and
            start_date <= record.timestamp <= end_date
        ]
        
        # Group by day and usage type
        daily_usage = {}
        for record in records:
            date_key = record.timestamp.date().isoformat()
            usage_type = record.usage_type.value
            
            if date_key not in daily_usage:
                daily_usage[date_key] = {}
            
            if usage_type not in daily_usage[date_key]:
                daily_usage[date_key][usage_type] = 0
            
            daily_usage[date_key][usage_type] += record.quantity
        
        # Calculate trends
        usage_trends = {}
        for usage_type in UsageType:
            usage_type_str = usage_type.value
            values = [
                daily_usage.get(date, {}).get(usage_type_str, 0)
                for date in sorted(daily_usage.keys())
            ]
            
            if values:
                usage_trends[usage_type_str] = {
                    "total": sum(values),
                    "average": sum(values) / len(values),
                    "max": max(values),
                    "min": min(values),
                    "trend": "increasing" if len(values) > 1 and values[-1] > values[0] else "stable"
                }
        
        return {
            "tenant_id": tenant_id,
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
                "days": days
            },
            "daily_usage": daily_usage,
            "usage_trends": usage_trends,
            "total_records": len(records)
        }
    
    async def reset_quotas(self, tenant_id: str):
        """Reset quotas for a tenant (monthly reset)."""
        quotas = await self.get_tenant_quotas(tenant_id)
        now = datetime.now()
        
        for quota in quotas:
            # Check if it's time to reset
            if now >= quota.reset_date:
                quota.current_usage = 0
                quota.updated_at = now
                
                # Set next reset date (monthly)
                next_month = now.replace(day=1) + timedelta(days=32)
                quota.reset_date = next_month.replace(day=1)
                
                logger.info(f"Reset quota for {tenant_id} {quota.usage_type.value}")
    
    async def get_system_usage_summary(self) -> Dict[str, Any]:
        """Get system-wide usage summary."""
        total_tenants = len(set(quota.tenant_id for quota in self.quotas.values()))
        total_usage_records = len(self.usage_records)
        total_alerts = len(self.alerts)
        total_billing = len(self.billing_records)
        
        # Usage by type across all tenants
        system_usage = {}
        for record in self.usage_records:
            usage_type = record.usage_type.value
            if usage_type not in system_usage:
                system_usage[usage_type] = 0
            system_usage[usage_type] += record.quantity
        
        # Revenue calculation
        total_revenue = sum(
            billing.total_amount for billing in self.billing_records
            if billing.status == "paid"
        )
        
        return {
            "total_tenants": total_tenants,
            "total_usage_records": total_usage_records,
            "total_alerts": total_alerts,
            "total_billing_records": total_billing,
            "system_usage": system_usage,
            "total_revenue": total_revenue,
            "generated_at": datetime.now().isoformat()
        }

# Global service instance
_pricing_service: Optional[PricingService] = None

async def get_pricing_service() -> PricingService:
    """Get the global pricing service instance."""
    global _pricing_service
    if _pricing_service is None:
        _pricing_service = PricingService()
    return _pricing_service

async def close_pricing_service():
    """Close the pricing service."""
    global _pricing_service
    if _pricing_service:
        _pricing_service = None
