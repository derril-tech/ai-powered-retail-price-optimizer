"""
FastAPI routes for pricing and usage metering
"""

from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from datetime import datetime, date
import logging

from packages.shared.pricing import (
    get_pricing_service, PricingService, PricingPlan, UsageQuota, UsageRecord,
    BillingRecord, UsageAlert, PlanType, UsageType, AlertType
)
from packages.shared.telemetry import get_telemetry_service

logger = logging.getLogger(__name__)
router = APIRouter()

# Pydantic models for API requests/responses
class PricingPlanResponse(BaseModel):
    plan_id: str
    plan_type: str
    name: str
    description: str
    monthly_price: float
    annual_price: float
    quotas: Dict[str, int]
    features: List[str]
    limits: Dict[str, Any]
    metadata: Dict[str, Any]

class UsageQuotaResponse(BaseModel):
    tenant_id: str
    plan_id: str
    usage_type: str
    limit: int
    current_usage: int
    reset_period: str
    reset_date: datetime
    created_at: datetime
    updated_at: datetime

class UsageRecordRequest(BaseModel):
    usage_type: str = Field(..., description="Type of usage to record")
    quantity: int = Field(..., description="Quantity to record")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Additional metadata")

class UsageSummaryResponse(BaseModel):
    tenant_id: str
    period: Dict[str, str]
    usage_by_type: Dict[str, int]
    quotas: Dict[str, Dict[str, Any]]
    total_records: int

class BillingRecordResponse(BaseModel):
    billing_id: str
    tenant_id: str
    plan_id: str
    period_start: datetime
    period_end: datetime
    base_amount: float
    usage_amount: float
    overage_amount: float
    total_amount: float
    status: str
    created_at: datetime
    paid_at: Optional[datetime]

class UsageAlertResponse(BaseModel):
    alert_id: str
    tenant_id: str
    alert_type: str
    usage_type: str
    threshold: float
    current_value: float
    message: str
    severity: str
    created_at: datetime
    acknowledged_at: Optional[datetime]
    resolved_at: Optional[datetime]

class CreateAlertRequest(BaseModel):
    alert_type: str = Field(..., description="Type of alert")
    usage_type: str = Field(..., description="Usage type to monitor")
    threshold: float = Field(..., description="Threshold value")
    message: str = Field(..., description="Alert message")
    severity: str = Field("medium", description="Alert severity")

class UsageAnalyticsResponse(BaseModel):
    tenant_id: str
    period: Dict[str, Any]
    daily_usage: Dict[str, Dict[str, int]]
    usage_trends: Dict[str, Dict[str, Any]]
    total_records: int

@router.get("/pricing/plans", response_model=List[PricingPlanResponse])
async def list_pricing_plans(
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """List all available pricing plans."""
    try:
        telemetry_service.increment_counter("pricing_plans_listed_total")
        
        plans = await pricing_service.list_plans()
        
        return [
            PricingPlanResponse(
                plan_id=plan.plan_id,
                plan_type=plan.plan_type.value,
                name=plan.name,
                description=plan.description,
                monthly_price=plan.monthly_price,
                annual_price=plan.annual_price,
                quotas=plan.quotas,
                features=plan.features,
                limits=plan.limits,
                metadata=plan.metadata
            )
            for plan in plans
        ]
        
    except Exception as e:
        logger.error(f"Error listing pricing plans: {e}")
        telemetry_service.increment_counter("pricing_plans_list_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to list pricing plans: {str(e)}")

@router.get("/pricing/plans/{plan_id}", response_model=PricingPlanResponse)
async def get_pricing_plan(
    plan_id: str,
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get a specific pricing plan."""
    try:
        telemetry_service.increment_counter("pricing_plan_get_total")
        
        plan = await pricing_service.get_plan(plan_id)
        if not plan:
            raise HTTPException(status_code=404, detail="Pricing plan not found")
        
        return PricingPlanResponse(
            plan_id=plan.plan_id,
            plan_type=plan.plan_type.value,
            name=plan.name,
            description=plan.description,
            monthly_price=plan.monthly_price,
            annual_price=plan.annual_price,
            quotas=plan.quotas,
            features=plan.features,
            limits=plan.limits,
            metadata=plan.metadata
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting pricing plan {plan_id}: {e}")
        telemetry_service.increment_counter("pricing_plan_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get pricing plan: {str(e)}")

@router.post("/pricing/tenants/{tenant_id}/quotas")
async def create_tenant_quotas(
    tenant_id: str,
    plan_id: str = Query(..., description="Plan ID to create quotas for"),
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Create usage quotas for a tenant."""
    try:
        telemetry_service.increment_counter("tenant_quotas_created_total")
        
        quotas = await pricing_service.create_tenant_quotas(tenant_id, plan_id)
        
        logger.info(f"Created quotas for tenant {tenant_id} on plan {plan_id}")
        
        return {
            "message": "Quotas created successfully",
            "tenant_id": tenant_id,
            "plan_id": plan_id,
            "quotas_count": len(quotas)
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating tenant quotas: {e}")
        telemetry_service.increment_counter("tenant_quotas_creation_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to create tenant quotas: {str(e)}")

@router.get("/pricing/tenants/{tenant_id}/quotas", response_model=List[UsageQuotaResponse])
async def get_tenant_quotas(
    tenant_id: str,
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get all quotas for a tenant."""
    try:
        telemetry_service.increment_counter("tenant_quotas_get_total")
        
        quotas = await pricing_service.get_tenant_quotas(tenant_id)
        
        return [
            UsageQuotaResponse(
                tenant_id=quota.tenant_id,
                plan_id=quota.plan_id,
                usage_type=quota.usage_type.value,
                limit=quota.limit,
                current_usage=quota.current_usage,
                reset_period=quota.reset_period,
                reset_date=quota.reset_date,
                created_at=quota.created_at,
                updated_at=quota.updated_at
            )
            for quota in quotas
        ]
        
    except Exception as e:
        logger.error(f"Error getting tenant quotas: {e}")
        telemetry_service.increment_counter("tenant_quotas_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get tenant quotas: {str(e)}")

@router.post("/pricing/tenants/{tenant_id}/usage")
async def record_usage(
    tenant_id: str,
    request: UsageRecordRequest,
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Record usage for a tenant."""
    try:
        telemetry_service.increment_counter("usage_recorded_total")
        
        # Validate usage type
        try:
            usage_type = UsageType(request.usage_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid usage type: {request.usage_type}")
        
        record = await pricing_service.record_usage(
            tenant_id=tenant_id,
            usage_type=usage_type,
            quantity=request.quantity,
            metadata=request.metadata
        )
        
        logger.info(f"Recorded usage for tenant {tenant_id}: {request.usage_type} +{request.quantity}")
        
        return {
            "message": "Usage recorded successfully",
            "record_id": record.record_id,
            "tenant_id": record.tenant_id,
            "usage_type": record.usage_type.value,
            "quantity": record.quantity,
            "timestamp": record.timestamp
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error recording usage: {e}")
        telemetry_service.increment_counter("usage_recording_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to record usage: {str(e)}")

@router.get("/pricing/tenants/{tenant_id}/usage/summary", response_model=UsageSummaryResponse)
async def get_usage_summary(
    tenant_id: str,
    start_date: Optional[date] = Query(None, description="Start date for usage summary"),
    end_date: Optional[date] = Query(None, description="End date for usage summary"),
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get usage summary for a tenant."""
    try:
        telemetry_service.increment_counter("usage_summary_get_total")
        
        # Convert date to datetime if provided
        start_dt = datetime.combine(start_date, datetime.min.time()) if start_date else None
        end_dt = datetime.combine(end_date, datetime.max.time()) if end_date else None
        
        summary = await pricing_service.get_usage_summary(tenant_id, start_dt, end_dt)
        
        return UsageSummaryResponse(
            tenant_id=summary["tenant_id"],
            period=summary["period"],
            usage_by_type=summary["usage_by_type"],
            quotas=summary["quotas"],
            total_records=summary["total_records"]
        )
        
    except Exception as e:
        logger.error(f"Error getting usage summary: {e}")
        telemetry_service.increment_counter("usage_summary_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get usage summary: {str(e)}")

@router.get("/pricing/tenants/{tenant_id}/usage/analytics", response_model=UsageAnalyticsResponse)
async def get_usage_analytics(
    tenant_id: str,
    days: int = Query(30, description="Number of days to analyze"),
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get detailed usage analytics for a tenant."""
    try:
        telemetry_service.increment_counter("usage_analytics_get_total")
        
        analytics = await pricing_service.get_usage_analytics(tenant_id, days)
        
        return UsageAnalyticsResponse(
            tenant_id=analytics["tenant_id"],
            period=analytics["period"],
            daily_usage=analytics["daily_usage"],
            usage_trends=analytics["usage_trends"],
            total_records=analytics["total_records"]
        )
        
    except Exception as e:
        logger.error(f"Error getting usage analytics: {e}")
        telemetry_service.increment_counter("usage_analytics_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get usage analytics: {str(e)}")

@router.post("/pricing/tenants/{tenant_id}/alerts")
async def create_usage_alert(
    tenant_id: str,
    request: CreateAlertRequest,
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Create a usage alert for a tenant."""
    try:
        telemetry_service.increment_counter("usage_alert_created_total")
        
        # Validate alert type and usage type
        try:
            alert_type = AlertType(request.alert_type)
            usage_type = UsageType(request.usage_type)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"Invalid type: {str(e)}")
        
        # Get current usage for the threshold
        quota = await pricing_service.get_quota(tenant_id, usage_type)
        current_value = quota.current_usage if quota else 0
        
        alert = await pricing_service.create_usage_alert(
            tenant_id=tenant_id,
            alert_type=alert_type,
            usage_type=usage_type,
            threshold=request.threshold,
            current_value=current_value,
            message=request.message,
            severity=request.severity
        )
        
        logger.info(f"Created usage alert for tenant {tenant_id}: {alert.alert_id}")
        
        return {
            "message": "Alert created successfully",
            "alert_id": alert.alert_id,
            "tenant_id": alert.tenant_id,
            "alert_type": alert.alert_type.value,
            "severity": alert.severity
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating usage alert: {e}")
        telemetry_service.increment_counter("usage_alert_creation_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to create usage alert: {str(e)}")

@router.get("/pricing/tenants/{tenant_id}/alerts", response_model=List[UsageAlertResponse])
async def get_tenant_alerts(
    tenant_id: str,
    status: Optional[str] = Query(None, description="Filter by alert status"),
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get alerts for a tenant."""
    try:
        telemetry_service.increment_counter("tenant_alerts_get_total")
        
        alerts = await pricing_service.get_tenant_alerts(tenant_id, status)
        
        return [
            UsageAlertResponse(
                alert_id=alert.alert_id,
                tenant_id=alert.tenant_id,
                alert_type=alert.alert_type.value,
                usage_type=alert.usage_type.value,
                threshold=alert.threshold,
                current_value=alert.current_value,
                message=alert.message,
                severity=alert.severity,
                created_at=alert.created_at,
                acknowledged_at=alert.acknowledged_at,
                resolved_at=alert.resolved_at
            )
            for alert in alerts
        ]
        
    except Exception as e:
        logger.error(f"Error getting tenant alerts: {e}")
        telemetry_service.increment_counter("tenant_alerts_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get tenant alerts: {str(e)}")

@router.put("/pricing/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(
    alert_id: str,
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Acknowledge an alert."""
    try:
        telemetry_service.increment_counter("alert_acknowledged_total")
        
        success = await pricing_service.acknowledge_alert(alert_id)
        if not success:
            raise HTTPException(status_code=404, detail="Alert not found")
        
        logger.info(f"Acknowledged alert: {alert_id}")
        
        return {"message": "Alert acknowledged successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error acknowledging alert: {e}")
        telemetry_service.increment_counter("alert_acknowledge_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to acknowledge alert: {str(e)}")

@router.put("/pricing/alerts/{alert_id}/resolve")
async def resolve_alert(
    alert_id: str,
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Resolve an alert."""
    try:
        telemetry_service.increment_counter("alert_resolved_total")
        
        success = await pricing_service.resolve_alert(alert_id)
        if not success:
            raise HTTPException(status_code=404, detail="Alert not found")
        
        logger.info(f"Resolved alert: {alert_id}")
        
        return {"message": "Alert resolved successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error resolving alert: {e}")
        telemetry_service.increment_counter("alert_resolve_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to resolve alert: {str(e)}")

@router.post("/pricing/tenants/{tenant_id}/billing/calculate")
async def calculate_billing(
    tenant_id: str,
    plan_id: str = Query(..., description="Plan ID for billing calculation"),
    period_start: date = Query(..., description="Billing period start date"),
    period_end: date = Query(..., description="Billing period end date"),
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Calculate billing for a tenant."""
    try:
        telemetry_service.increment_counter("billing_calculated_total")
        
        # Convert dates to datetime
        start_dt = datetime.combine(period_start, datetime.min.time())
        end_dt = datetime.combine(period_end, datetime.max.time())
        
        billing = await pricing_service.calculate_billing(tenant_id, plan_id, start_dt, end_dt)
        
        logger.info(f"Calculated billing for tenant {tenant_id}: ${billing.total_amount:.2f}")
        
        return {
            "message": "Billing calculated successfully",
            "billing_id": billing.billing_id,
            "tenant_id": billing.tenant_id,
            "total_amount": billing.total_amount,
            "status": billing.status
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error calculating billing: {e}")
        telemetry_service.increment_counter("billing_calculation_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to calculate billing: {str(e)}")

@router.get("/pricing/tenants/{tenant_id}/billing/history", response_model=List[BillingRecordResponse])
async def get_billing_history(
    tenant_id: str,
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get billing history for a tenant."""
    try:
        telemetry_service.increment_counter("billing_history_get_total")
        
        billing_records = await pricing_service.get_billing_history(tenant_id)
        
        return [
            BillingRecordResponse(
                billing_id=billing.billing_id,
                tenant_id=billing.tenant_id,
                plan_id=billing.plan_id,
                period_start=billing.period_start,
                period_end=billing.period_end,
                base_amount=billing.base_amount,
                usage_amount=billing.usage_amount,
                overage_amount=billing.overage_amount,
                total_amount=billing.total_amount,
                status=billing.status,
                created_at=billing.created_at,
                paid_at=billing.paid_at
            )
            for billing in billing_records
        ]
        
    except Exception as e:
        logger.error(f"Error getting billing history: {e}")
        telemetry_service.increment_counter("billing_history_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get billing history: {str(e)}")

@router.put("/pricing/billing/{billing_id}/mark-paid")
async def mark_billing_paid(
    billing_id: str,
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Mark a billing record as paid."""
    try:
        telemetry_service.increment_counter("billing_marked_paid_total")
        
        success = await pricing_service.mark_billing_paid(billing_id)
        if not success:
            raise HTTPException(status_code=404, detail="Billing record not found")
        
        logger.info(f"Marked billing as paid: {billing_id}")
        
        return {"message": "Billing marked as paid successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error marking billing as paid: {e}")
        telemetry_service.increment_counter("billing_mark_paid_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to mark billing as paid: {str(e)}")

@router.get("/pricing/quotas/check")
async def check_quota(
    tenant_id: str = Query(..., description="Tenant ID"),
    usage_type: str = Query(..., description="Usage type to check"),
    required_quantity: int = Query(1, description="Required quantity"),
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Check if a tenant has sufficient quota for an operation."""
    try:
        telemetry_service.increment_counter("quota_check_total")
        
        # Validate usage type
        try:
            usage_type_enum = UsageType(usage_type)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid usage type: {usage_type}")
        
        has_quota, quota = await pricing_service.check_quota(tenant_id, usage_type_enum, required_quantity)
        
        return {
            "tenant_id": tenant_id,
            "usage_type": usage_type,
            "required_quantity": required_quantity,
            "has_sufficient_quota": has_quota,
            "quota_info": {
                "limit": quota.limit if quota else None,
                "current_usage": quota.current_usage if quota else None,
                "remaining": max(0, quota.limit - quota.current_usage) if quota else None
            } if quota else None
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error checking quota: {e}")
        telemetry_service.increment_counter("quota_check_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to check quota: {str(e)}")

@router.post("/pricing/quotas/reset")
async def reset_quotas(
    tenant_id: str = Query(..., description="Tenant ID to reset quotas for"),
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Reset quotas for a tenant (monthly reset)."""
    try:
        telemetry_service.increment_counter("quotas_reset_total")
        
        await pricing_service.reset_quotas(tenant_id)
        
        logger.info(f"Reset quotas for tenant: {tenant_id}")
        
        return {"message": "Quotas reset successfully"}
        
    except Exception as e:
        logger.error(f"Error resetting quotas: {e}")
        telemetry_service.increment_counter("quotas_reset_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to reset quotas: {str(e)}")

@router.get("/pricing/system/summary")
async def get_system_usage_summary(
    pricing_service: PricingService = Depends(get_pricing_service),
    telemetry_service = Depends(get_telemetry_service)
):
    """Get system-wide usage summary."""
    try:
        telemetry_service.increment_counter("system_summary_get_total")
        
        summary = await pricing_service.get_system_usage_summary()
        
        return summary
        
    except Exception as e:
        logger.error(f"Error getting system summary: {e}")
        telemetry_service.increment_counter("system_summary_get_failed_total")
        raise HTTPException(status_code=500, detail=f"Failed to get system summary: {str(e)}")
