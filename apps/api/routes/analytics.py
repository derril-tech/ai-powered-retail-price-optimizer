"""
Analytics API Routes

This module provides endpoints for accessing ClickHouse materialized views
for daily KPIs, cohort analysis, and seasonality analysis.
"""

import asyncio
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from packages.shared.database import get_database_session
from packages.shared.telemetry import get_telemetry_service

logger = structlog.get_logger(__name__)
router = APIRouter()


# ============================================================================
# PYDANTIC MODELS
# ============================================================================

class DailyRevenueKPI(BaseModel):
    """Daily revenue KPI model."""
    organization_id: str
    date: date
    daily_revenue: float
    daily_units_sold: int
    daily_orders: int
    avg_order_value: float
    avg_unit_price: float


class DailyMarginKPI(BaseModel):
    """Daily margin KPI model."""
    organization_id: str
    date: date
    revenue: float
    estimated_cost: float
    gross_margin: float
    margin_percentage: float


class DailyElasticityKPI(BaseModel):
    """Daily elasticity KPI model."""
    organization_id: str
    variant_id: str
    date: date
    avg_price: float
    total_quantity: int
    price_points: int
    price_quantity_correlation: Optional[float]


class CohortAnalysis(BaseModel):
    """Cohort analysis model."""
    organization_id: str
    cohort_date: date
    days_since_cohort: int
    unique_products_purchased: int
    total_quantity: int
    total_revenue: float
    purchase_count: int
    unique_days_purchased: int


class ProductCohortAnalysis(BaseModel):
    """Product cohort analysis model."""
    organization_id: str
    variant_id: str
    cohort_date: date
    days_since_cohort: int
    total_quantity: int
    total_revenue: float
    sale_count: int
    avg_price: float
    unique_days_sold: int


class WeeklySeasonality(BaseModel):
    """Weekly seasonality model."""
    organization_id: str
    variant_id: str
    year: int
    week_of_year: int
    weekly_quantity: int
    weekly_revenue: float
    weekly_orders: int
    weekly_avg_price: float
    unique_days: int


class MonthlySeasonality(BaseModel):
    """Monthly seasonality model."""
    organization_id: str
    variant_id: str
    year: int
    month: int
    monthly_quantity: int
    monthly_revenue: float
    monthly_orders: int
    monthly_avg_price: float
    unique_days: int


class DayOfWeekSeasonality(BaseModel):
    """Day of week seasonality model."""
    organization_id: str
    variant_id: str
    day_of_week: int
    total_quantity: int
    total_revenue: float
    total_orders: int
    avg_price: float
    unique_days: int


class PriceElasticityTrend(BaseModel):
    """Price elasticity trend model."""
    organization_id: str
    variant_id: str
    month: str
    avg_price: float
    total_quantity: int
    price_elasticity_estimate: Optional[float]
    price_quantity_correlation: Optional[float]
    data_points: int


class DemandForecastingFeature(BaseModel):
    """Demand forecasting feature model."""
    organization_id: str
    variant_id: str
    date: date
    daily_demand: int
    daily_avg_price: float
    demand_lag_1: Optional[int]
    demand_lag_7: Optional[int]
    demand_lag_30: Optional[int]
    demand_7d_avg: Optional[float]
    demand_30d_avg: Optional[float]
    day_of_week: int
    month: int
    quarter: int


class OptimizationPerformance(BaseModel):
    """Optimization performance model."""
    organization_id: str
    date: date
    total_recommendations: int
    approved_recommendations: int
    published_recommendations: int
    avg_price_change: float
    avg_price_change_percent: float
    expected_revenue_uplift: Optional[float]
    expected_margin_uplift: Optional[float]


class DailyDashboard(BaseModel):
    """Daily dashboard model."""
    organization_id: str
    date: date
    daily_revenue: float
    daily_units_sold: int
    daily_orders: int
    avg_order_value: float
    gross_margin: Optional[float]
    margin_percentage: Optional[float]
    total_recommendations: Optional[int]
    approved_recommendations: Optional[int]
    published_recommendations: Optional[int]
    avg_price_change_percent: Optional[float]
    expected_revenue_uplift: Optional[float]
    expected_margin_uplift: Optional[float]


# ============================================================================
# DAILY KPIs ENDPOINTS
# ============================================================================

@router.get("/daily-revenue-kpis", response_model=List[DailyRevenueKPI])
async def get_daily_revenue_kpis(
    organization_id: str = Query(..., description="Organization ID"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    db_session = Depends(get_database_session)
):
    """Get daily revenue KPIs for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.daily_revenue_kpis.requested")
        
        query = """
            SELECT 
                organization_id,
                date,
                daily_revenue,
                daily_units_sold,
                daily_orders,
                avg_order_value,
                avg_unit_price
            FROM daily_revenue_kpis
            WHERE organization_id = :organization_id
                AND date BETWEEN :start_date AND :end_date
            ORDER BY date DESC
        """
        
        result = await db_session.execute(
            query,
            {
                "organization_id": organization_id,
                "start_date": start_date,
                "end_date": end_date
            }
        )
        
        rows = result.fetchall()
        kpis = [
            DailyRevenueKPI(
                organization_id=row[0],
                date=row[1],
                daily_revenue=float(row[2]),
                daily_units_sold=int(row[3]),
                daily_orders=int(row[4]),
                avg_order_value=float(row[5]),
                avg_unit_price=float(row[6])
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved daily revenue KPIs",
            organization_id=organization_id,
            start_date=start_date,
            end_date=end_date,
            count=len(kpis)
        )
        
        return kpis
        
    except Exception as e:
        logger.error(
            "Failed to retrieve daily revenue KPIs",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve daily revenue KPIs")


@router.get("/daily-margin-kpis", response_model=List[DailyMarginKPI])
async def get_daily_margin_kpis(
    organization_id: str = Query(..., description="Organization ID"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    db_session = Depends(get_database_session)
):
    """Get daily margin KPIs for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.daily_margin_kpis.requested")
        
        query = """
            SELECT 
                organization_id,
                date,
                revenue,
                estimated_cost,
                gross_margin,
                margin_percentage
            FROM daily_margin_kpis
            WHERE organization_id = :organization_id
                AND date BETWEEN :start_date AND :end_date
            ORDER BY date DESC
        """
        
        result = await db_session.execute(
            query,
            {
                "organization_id": organization_id,
                "start_date": start_date,
                "end_date": end_date
            }
        )
        
        rows = result.fetchall()
        kpis = [
            DailyMarginKPI(
                organization_id=row[0],
                date=row[1],
                revenue=float(row[2]),
                estimated_cost=float(row[3]),
                gross_margin=float(row[4]),
                margin_percentage=float(row[5])
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved daily margin KPIs",
            organization_id=organization_id,
            start_date=start_date,
            end_date=end_date,
            count=len(kpis)
        )
        
        return kpis
        
    except Exception as e:
        logger.error(
            "Failed to retrieve daily margin KPIs",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve daily margin KPIs")


@router.get("/daily-elasticity-kpis", response_model=List[DailyElasticityKPI])
async def get_daily_elasticity_kpis(
    organization_id: str = Query(..., description="Organization ID"),
    variant_id: Optional[str] = Query(None, description="Variant ID (optional)"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    db_session = Depends(get_database_session)
):
    """Get daily elasticity KPIs for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.daily_elasticity_kpis.requested")
        
        query = """
            SELECT 
                organization_id,
                variant_id,
                date,
                avg_price,
                total_quantity,
                price_points,
                price_quantity_correlation
            FROM daily_elasticity_kpis
            WHERE organization_id = :organization_id
                AND date BETWEEN :start_date AND :end_date
        """
        
        params = {
            "organization_id": organization_id,
            "start_date": start_date,
            "end_date": end_date
        }
        
        if variant_id:
            query += " AND variant_id = :variant_id"
            params["variant_id"] = variant_id
        
        query += " ORDER BY date DESC, variant_id"
        
        result = await db_session.execute(query, params)
        
        rows = result.fetchall()
        kpis = [
            DailyElasticityKPI(
                organization_id=row[0],
                variant_id=row[1],
                date=row[2],
                avg_price=float(row[3]),
                total_quantity=int(row[4]),
                price_points=int(row[5]),
                price_quantity_correlation=float(row[6]) if row[6] is not None else None
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved daily elasticity KPIs",
            organization_id=organization_id,
            variant_id=variant_id,
            start_date=start_date,
            end_date=end_date,
            count=len(kpis)
        )
        
        return kpis
        
    except Exception as e:
        logger.error(
            "Failed to retrieve daily elasticity KPIs",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve daily elasticity KPIs")


# ============================================================================
# COHORT ANALYSIS ENDPOINTS
# ============================================================================

@router.get("/customer-cohort-analysis", response_model=List[CohortAnalysis])
async def get_customer_cohort_analysis(
    organization_id: str = Query(..., description="Organization ID"),
    cohort_start_date: date = Query(..., description="Cohort start date"),
    cohort_end_date: date = Query(..., description="Cohort end date"),
    max_days_since_cohort: int = Query(365, description="Maximum days since cohort"),
    db_session = Depends(get_database_session)
):
    """Get customer cohort analysis for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.customer_cohort_analysis.requested")
        
        query = """
            SELECT 
                organization_id,
                cohort_date,
                days_since_cohort,
                unique_products_purchased,
                total_quantity,
                total_revenue,
                purchase_count,
                unique_days_purchased
            FROM customer_cohort_analysis
            WHERE organization_id = :organization_id
                AND cohort_date BETWEEN :cohort_start_date AND :cohort_end_date
                AND days_since_cohort <= :max_days_since_cohort
            ORDER BY cohort_date DESC, days_since_cohort
        """
        
        result = await db_session.execute(
            query,
            {
                "organization_id": organization_id,
                "cohort_start_date": cohort_start_date,
                "cohort_end_date": cohort_end_date,
                "max_days_since_cohort": max_days_since_cohort
            }
        )
        
        rows = result.fetchall()
        cohorts = [
            CohortAnalysis(
                organization_id=row[0],
                cohort_date=row[1],
                days_since_cohort=int(row[2]),
                unique_products_purchased=int(row[3]),
                total_quantity=int(row[4]),
                total_revenue=float(row[5]),
                purchase_count=int(row[6]),
                unique_days_purchased=int(row[7])
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved customer cohort analysis",
            organization_id=organization_id,
            cohort_start_date=cohort_start_date,
            cohort_end_date=cohort_end_date,
            count=len(cohorts)
        )
        
        return cohorts
        
    except Exception as e:
        logger.error(
            "Failed to retrieve customer cohort analysis",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve customer cohort analysis")


@router.get("/product-cohort-analysis", response_model=List[ProductCohortAnalysis])
async def get_product_cohort_analysis(
    organization_id: str = Query(..., description="Organization ID"),
    variant_id: Optional[str] = Query(None, description="Variant ID (optional)"),
    cohort_start_date: date = Query(..., description="Cohort start date"),
    cohort_end_date: date = Query(..., description="Cohort end date"),
    max_days_since_cohort: int = Query(365, description="Maximum days since cohort"),
    db_session = Depends(get_database_session)
):
    """Get product cohort analysis for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.product_cohort_analysis.requested")
        
        query = """
            SELECT 
                organization_id,
                variant_id,
                cohort_date,
                days_since_cohort,
                total_quantity,
                total_revenue,
                sale_count,
                avg_price,
                unique_days_sold
            FROM product_cohort_analysis
            WHERE organization_id = :organization_id
                AND cohort_date BETWEEN :cohort_start_date AND :cohort_end_date
                AND days_since_cohort <= :max_days_since_cohort
        """
        
        params = {
            "organization_id": organization_id,
            "cohort_start_date": cohort_start_date,
            "cohort_end_date": cohort_end_date,
            "max_days_since_cohort": max_days_since_cohort
        }
        
        if variant_id:
            query += " AND variant_id = :variant_id"
            params["variant_id"] = variant_id
        
        query += " ORDER BY cohort_date DESC, days_since_cohort, variant_id"
        
        result = await db_session.execute(query, params)
        
        rows = result.fetchall()
        cohorts = [
            ProductCohortAnalysis(
                organization_id=row[0],
                variant_id=row[1],
                cohort_date=row[2],
                days_since_cohort=int(row[3]),
                total_quantity=int(row[4]),
                total_revenue=float(row[5]),
                sale_count=int(row[6]),
                avg_price=float(row[7]),
                unique_days_sold=int(row[8])
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved product cohort analysis",
            organization_id=organization_id,
            variant_id=variant_id,
            cohort_start_date=cohort_start_date,
            cohort_end_date=cohort_end_date,
            count=len(cohorts)
        )
        
        return cohorts
        
    except Exception as e:
        logger.error(
            "Failed to retrieve product cohort analysis",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve product cohort analysis")


# ============================================================================
# SEASONALITY ANALYSIS ENDPOINTS
# ============================================================================

@router.get("/weekly-seasonality", response_model=List[WeeklySeasonality])
async def get_weekly_seasonality(
    organization_id: str = Query(..., description="Organization ID"),
    variant_id: Optional[str] = Query(None, description="Variant ID (optional)"),
    year: Optional[int] = Query(None, description="Year (optional)"),
    db_session = Depends(get_database_session)
):
    """Get weekly seasonality analysis for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.weekly_seasonality.requested")
        
        query = """
            SELECT 
                organization_id,
                variant_id,
                year,
                week_of_year,
                weekly_quantity,
                weekly_revenue,
                weekly_orders,
                weekly_avg_price,
                unique_days
            FROM weekly_seasonality
            WHERE organization_id = :organization_id
        """
        
        params = {"organization_id": organization_id}
        
        if variant_id:
            query += " AND variant_id = :variant_id"
            params["variant_id"] = variant_id
        
        if year:
            query += " AND year = :year"
            params["year"] = year
        
        query += " ORDER BY year DESC, week_of_year DESC"
        
        result = await db_session.execute(query, params)
        
        rows = result.fetchall()
        seasonality = [
            WeeklySeasonality(
                organization_id=row[0],
                variant_id=row[1],
                year=int(row[2]),
                week_of_year=int(row[3]),
                weekly_quantity=int(row[4]),
                weekly_revenue=float(row[5]),
                weekly_orders=int(row[6]),
                weekly_avg_price=float(row[7]),
                unique_days=int(row[8])
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved weekly seasonality",
            organization_id=organization_id,
            variant_id=variant_id,
            year=year,
            count=len(seasonality)
        )
        
        return seasonality
        
    except Exception as e:
        logger.error(
            "Failed to retrieve weekly seasonality",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve weekly seasonality")


@router.get("/monthly-seasonality", response_model=List[MonthlySeasonality])
async def get_monthly_seasonality(
    organization_id: str = Query(..., description="Organization ID"),
    variant_id: Optional[str] = Query(None, description="Variant ID (optional)"),
    year: Optional[int] = Query(None, description="Year (optional)"),
    db_session = Depends(get_database_session)
):
    """Get monthly seasonality analysis for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.monthly_seasonality.requested")
        
        query = """
            SELECT 
                organization_id,
                variant_id,
                year,
                month,
                monthly_quantity,
                monthly_revenue,
                monthly_orders,
                monthly_avg_price,
                unique_days
            FROM monthly_seasonality
            WHERE organization_id = :organization_id
        """
        
        params = {"organization_id": organization_id}
        
        if variant_id:
            query += " AND variant_id = :variant_id"
            params["variant_id"] = variant_id
        
        if year:
            query += " AND year = :year"
            params["year"] = year
        
        query += " ORDER BY year DESC, month DESC"
        
        result = await db_session.execute(query, params)
        
        rows = result.fetchall()
        seasonality = [
            MonthlySeasonality(
                organization_id=row[0],
                variant_id=row[1],
                year=int(row[2]),
                month=int(row[3]),
                monthly_quantity=int(row[4]),
                monthly_revenue=float(row[5]),
                monthly_orders=int(row[6]),
                monthly_avg_price=float(row[7]),
                unique_days=int(row[8])
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved monthly seasonality",
            organization_id=organization_id,
            variant_id=variant_id,
            year=year,
            count=len(seasonality)
        )
        
        return seasonality
        
    except Exception as e:
        logger.error(
            "Failed to retrieve monthly seasonality",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve monthly seasonality")


@router.get("/day-of-week-seasonality", response_model=List[DayOfWeekSeasonality])
async def get_day_of_week_seasonality(
    organization_id: str = Query(..., description="Organization ID"),
    variant_id: Optional[str] = Query(None, description="Variant ID (optional)"),
    db_session = Depends(get_database_session)
):
    """Get day of week seasonality analysis for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.day_of_week_seasonality.requested")
        
        query = """
            SELECT 
                organization_id,
                variant_id,
                day_of_week,
                total_quantity,
                total_revenue,
                total_orders,
                avg_price,
                unique_days
            FROM day_of_week_seasonality
            WHERE organization_id = :organization_id
        """
        
        params = {"organization_id": organization_id}
        
        if variant_id:
            query += " AND variant_id = :variant_id"
            params["variant_id"] = variant_id
        
        query += " ORDER BY day_of_week"
        
        result = await db_session.execute(query, params)
        
        rows = result.fetchall()
        seasonality = [
            DayOfWeekSeasonality(
                organization_id=row[0],
                variant_id=row[1],
                day_of_week=int(row[2]),
                total_quantity=int(row[3]),
                total_revenue=float(row[4]),
                total_orders=int(row[5]),
                avg_price=float(row[6]),
                unique_days=int(row[7])
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved day of week seasonality",
            organization_id=organization_id,
            variant_id=variant_id,
            count=len(seasonality)
        )
        
        return seasonality
        
    except Exception as e:
        logger.error(
            "Failed to retrieve day of week seasonality",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve day of week seasonality")


# ============================================================================
# ADVANCED ANALYTICS ENDPOINTS
# ============================================================================

@router.get("/price-elasticity-trends", response_model=List[PriceElasticityTrend])
async def get_price_elasticity_trends(
    organization_id: str = Query(..., description="Organization ID"),
    variant_id: Optional[str] = Query(None, description="Variant ID (optional)"),
    start_month: Optional[str] = Query(None, description="Start month (YYYYMM format)"),
    end_month: Optional[str] = Query(None, description="End month (YYYYMM format)"),
    db_session = Depends(get_database_session)
):
    """Get price elasticity trends for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.price_elasticity_trends.requested")
        
        query = """
            SELECT 
                organization_id,
                variant_id,
                month,
                avg_price,
                total_quantity,
                price_elasticity_estimate,
                price_quantity_correlation,
                data_points
            FROM price_elasticity_trends
            WHERE organization_id = :organization_id
        """
        
        params = {"organization_id": organization_id}
        
        if variant_id:
            query += " AND variant_id = :variant_id"
            params["variant_id"] = variant_id
        
        if start_month:
            query += " AND month >= :start_month"
            params["start_month"] = start_month
        
        if end_month:
            query += " AND month <= :end_month"
            params["end_month"] = end_month
        
        query += " ORDER BY month DESC"
        
        result = await db_session.execute(query, params)
        
        rows = result.fetchall()
        trends = [
            PriceElasticityTrend(
                organization_id=row[0],
                variant_id=row[1],
                month=row[2],
                avg_price=float(row[3]),
                total_quantity=int(row[4]),
                price_elasticity_estimate=float(row[5]) if row[5] is not None else None,
                price_quantity_correlation=float(row[6]) if row[6] is not None else None,
                data_points=int(row[7])
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved price elasticity trends",
            organization_id=organization_id,
            variant_id=variant_id,
            count=len(trends)
        )
        
        return trends
        
    except Exception as e:
        logger.error(
            "Failed to retrieve price elasticity trends",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve price elasticity trends")


@router.get("/demand-forecasting-features", response_model=List[DemandForecastingFeature])
async def get_demand_forecasting_features(
    organization_id: str = Query(..., description="Organization ID"),
    variant_id: Optional[str] = Query(None, description="Variant ID (optional)"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    db_session = Depends(get_database_session)
):
    """Get demand forecasting features for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.demand_forecasting_features.requested")
        
        query = """
            SELECT 
                organization_id,
                variant_id,
                date,
                daily_demand,
                daily_avg_price,
                demand_lag_1,
                demand_lag_7,
                demand_lag_30,
                demand_7d_avg,
                demand_30d_avg,
                day_of_week,
                month,
                quarter
            FROM demand_forecasting_features
            WHERE organization_id = :organization_id
                AND date BETWEEN :start_date AND :end_date
        """
        
        params = {
            "organization_id": organization_id,
            "start_date": start_date,
            "end_date": end_date
        }
        
        if variant_id:
            query += " AND variant_id = :variant_id"
            params["variant_id"] = variant_id
        
        query += " ORDER BY date DESC"
        
        result = await db_session.execute(query, params)
        
        rows = result.fetchall()
        features = [
            DemandForecastingFeature(
                organization_id=row[0],
                variant_id=row[1],
                date=row[2],
                daily_demand=int(row[3]),
                daily_avg_price=float(row[4]),
                demand_lag_1=int(row[5]) if row[5] is not None else None,
                demand_lag_7=int(row[6]) if row[6] is not None else None,
                demand_lag_30=int(row[7]) if row[7] is not None else None,
                demand_7d_avg=float(row[8]) if row[8] is not None else None,
                demand_30d_avg=float(row[9]) if row[9] is not None else None,
                day_of_week=int(row[10]),
                month=int(row[11]),
                quarter=int(row[12])
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved demand forecasting features",
            organization_id=organization_id,
            variant_id=variant_id,
            start_date=start_date,
            end_date=end_date,
            count=len(features)
        )
        
        return features
        
    except Exception as e:
        logger.error(
            "Failed to retrieve demand forecasting features",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve demand forecasting features")


@router.get("/optimization-performance", response_model=List[OptimizationPerformance])
async def get_optimization_performance(
    organization_id: str = Query(..., description="Organization ID"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    db_session = Depends(get_database_session)
):
    """Get optimization performance metrics for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.optimization_performance.requested")
        
        query = """
            SELECT 
                organization_id,
                date,
                total_recommendations,
                approved_recommendations,
                published_recommendations,
                avg_price_change,
                avg_price_change_percent,
                expected_revenue_uplift,
                expected_margin_uplift
            FROM optimization_performance
            WHERE organization_id = :organization_id
                AND date BETWEEN :start_date AND :end_date
            ORDER BY date DESC
        """
        
        result = await db_session.execute(
            query,
            {
                "organization_id": organization_id,
                "start_date": start_date,
                "end_date": end_date
            }
        )
        
        rows = result.fetchall()
        performance = [
            OptimizationPerformance(
                organization_id=row[0],
                date=row[1],
                total_recommendations=int(row[2]),
                approved_recommendations=int(row[3]),
                published_recommendations=int(row[4]),
                avg_price_change=float(row[5]),
                avg_price_change_percent=float(row[6]),
                expected_revenue_uplift=float(row[7]) if row[7] is not None else None,
                expected_margin_uplift=float(row[8]) if row[8] is not None else None
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved optimization performance",
            organization_id=organization_id,
            start_date=start_date,
            end_date=end_date,
            count=len(performance)
        )
        
        return performance
        
    except Exception as e:
        logger.error(
            "Failed to retrieve optimization performance",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve optimization performance")


# ============================================================================
# DASHBOARD ENDPOINTS
# ============================================================================

@router.get("/daily-dashboard", response_model=List[DailyDashboard])
async def get_daily_dashboard(
    organization_id: str = Query(..., description="Organization ID"),
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    db_session = Depends(get_database_session)
):
    """Get comprehensive daily dashboard data for an organization."""
    try:
        telemetry = get_telemetry_service()
        if telemetry:
            telemetry.metrics.increment_counter("analytics.daily_dashboard.requested")
        
        query = """
            SELECT 
                organization_id,
                date,
                daily_revenue,
                daily_units_sold,
                daily_orders,
                avg_order_value,
                gross_margin,
                margin_percentage,
                total_recommendations,
                approved_recommendations,
                published_recommendations,
                avg_price_change_percent,
                expected_revenue_uplift,
                expected_margin_uplift
            FROM daily_dashboard
            WHERE organization_id = :organization_id
                AND date BETWEEN :start_date AND :end_date
            ORDER BY date DESC
        """
        
        result = await db_session.execute(
            query,
            {
                "organization_id": organization_id,
                "start_date": start_date,
                "end_date": end_date
            }
        )
        
        rows = result.fetchall()
        dashboard = [
            DailyDashboard(
                organization_id=row[0],
                date=row[1],
                daily_revenue=float(row[2]),
                daily_units_sold=int(row[3]),
                daily_orders=int(row[4]),
                avg_order_value=float(row[5]),
                gross_margin=float(row[6]) if row[6] is not None else None,
                margin_percentage=float(row[7]) if row[7] is not None else None,
                total_recommendations=int(row[8]) if row[8] is not None else None,
                approved_recommendations=int(row[9]) if row[9] is not None else None,
                published_recommendations=int(row[10]) if row[10] is not None else None,
                avg_price_change_percent=float(row[11]) if row[11] is not None else None,
                expected_revenue_uplift=float(row[12]) if row[12] is not None else None,
                expected_margin_uplift=float(row[13]) if row[13] is not None else None
            )
            for row in rows
        ]
        
        logger.info(
            "Retrieved daily dashboard",
            organization_id=organization_id,
            start_date=start_date,
            end_date=end_date,
            count=len(dashboard)
        )
        
        return dashboard
        
    except Exception as e:
        logger.error(
            "Failed to retrieve daily dashboard",
            organization_id=organization_id,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail="Failed to retrieve daily dashboard")
