"""
Simulation API Routes - What-if analysis and tornado sensitivity
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from typing import List, Dict, Optional
import uuid
from datetime import datetime, timezone

from shared.models import (
    SimulationRequest, SimulationResponse, SimulationScenario,
    TornadoAnalysisResponse, SimulationSummary, ProductSimulationResult
)
from shared.database import get_postgres_pool, get_clickhouse_client
from shared.messaging import get_nats_client, publish_event
from shared.auth import get_current_user, User
from shared.validation import validate_organization_access

router = APIRouter(prefix="/simulation", tags=["simulation"])

@router.post("/what-if", response_model=SimulationResponse)
async def create_what_if_analysis(
    request: SimulationRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user)
):
    """Create a what-if analysis simulation"""
    
    # Validate organization access
    await validate_organization_access(current_user, request.organization_id)
    
    # Generate simulation ID
    simulation_id = str(uuid.uuid4())
    
    # Validate scenarios
    if not request.price_scenarios:
        raise HTTPException(status_code=400, detail="At least one price scenario is required")
    
    for scenario in request.price_scenarios:
        if not scenario.price_changes:
            raise HTTPException(status_code=400, detail="Each scenario must have price changes")
    
    # Start background simulation
    background_tasks.add_task(
        run_simulation_worker,
        request.organization_id,
        request.product_ids,
        request.price_scenarios,
        simulation_id
    )
    
    return SimulationResponse(
        simulation_id=simulation_id,
        organization_id=request.organization_id,
        product_ids=request.product_ids,
        scenarios_count=len(request.price_scenarios),
        status="processing",
        created_at=datetime.now(timezone.utc),
        estimated_completion=None
    )

@router.get("/{simulation_id}", response_model=SimulationSummary)
async def get_simulation_results(
    simulation_id: str,
    organization_id: str,
    current_user: User = Depends(get_current_user)
):
    """Get simulation results"""
    
    # Validate organization access
    await validate_organization_access(current_user, organization_id)
    
    # Get simulation results from ClickHouse
    clickhouse_client = get_clickhouse_client()
    
    # Get simulation summary
    summary_query = f"""
        SELECT 
            simulation_id,
            scenario_name,
            products_count,
            avg_price_change_pct,
            avg_demand_change_pct,
            avg_revenue_change_pct,
            avg_profit_change_pct,
            total_revenue,
            total_profit,
            total_units,
            event_date
        FROM simulation_summaries
        WHERE organization_id = '{organization_id}'
            AND simulation_id = '{simulation_id}'
        ORDER BY scenario_name
    """
    
    summary_results = clickhouse_client.execute(summary_query)
    
    if not summary_results:
        raise HTTPException(status_code=404, detail="Simulation not found")
    
    # Get detailed product results
    details_query = f"""
        SELECT 
            product_id,
            variant_id,
            scenario_name,
            current_price,
            new_price,
            price_change_pct,
            current_demand,
            new_demand,
            demand_change_pct,
            current_revenue,
            new_revenue,
            revenue_change_pct,
            current_profit,
            new_profit,
            profit_change_pct
        FROM simulation_events
        WHERE organization_id = '{organization_id}'
            AND simulation_id = '{simulation_id}'
        ORDER BY scenario_name, product_id, variant_id
    """
    
    detail_results = clickhouse_client.execute(details_query)
    
    # Format results
    scenarios = []
    for row in summary_results:
        scenario = SimulationScenario(
            name=row[1],
            products_count=row[2],
            avg_price_change_pct=row[3],
            avg_demand_change_pct=row[4],
            avg_revenue_change_pct=row[5],
            avg_profit_change_pct=row[6],
            total_revenue=row[7],
            total_profit=row[8],
            total_units=row[9]
        )
        scenarios.append(scenario)
    
    # Group product results by scenario
    product_results = {}
    for row in detail_results:
        scenario_name = row[2]
        if scenario_name not in product_results:
            product_results[scenario_name] = []
        
        product_result = ProductSimulationResult(
            product_id=row[0],
            variant_id=row[1],
            current_price=row[3],
            new_price=row[4],
            price_change_pct=row[5],
            current_demand=row[6],
            new_demand=row[7],
            demand_change_pct=row[8],
            current_revenue=row[9],
            new_revenue=row[10],
            revenue_change_pct=row[11],
            current_profit=row[12],
            new_profit=row[13],
            profit_change_pct=row[14]
        )
        product_results[scenario_name].append(product_result)
    
    return SimulationSummary(
        simulation_id=simulation_id,
        organization_id=organization_id,
        scenarios=scenarios,
        product_results=product_results,
        created_at=datetime.now(timezone.utc)
    )

@router.get("/{simulation_id}/tornado", response_model=TornadoAnalysisResponse)
async def get_tornado_analysis(
    simulation_id: str,
    organization_id: str,
    current_user: User = Depends(get_current_user)
):
    """Get tornado sensitivity analysis results"""
    
    # Validate organization access
    await validate_organization_access(current_user, organization_id)
    
    # Get tornado analysis results
    clickhouse_client = get_clickhouse_client()
    
    query = f"""
        SELECT 
            parameter,
            max_impact_range,
            max_low_impact,
            max_high_impact,
            avg_parameter_value
        FROM tornado_rankings
        WHERE organization_id = '{organization_id}'
            AND simulation_id = '{simulation_id}'
        ORDER BY max_impact_range DESC
    """
    
    results = clickhouse_client.execute(query)
    
    if not results:
        raise HTTPException(status_code=404, detail="Tornado analysis not found")
    
    # Format results
    parameters = []
    for row in results:
        parameter = {
            "name": row[0],
            "impact_range": row[1],
            "low_impact": row[2],
            "high_impact": row[3],
            "avg_value": row[4]
        }
        parameters.append(parameter)
    
    return TornadoAnalysisResponse(
        simulation_id=simulation_id,
        organization_id=organization_id,
        parameters=parameters,
        created_at=datetime.now(timezone.utc)
    )

@router.get("/{simulation_id}/plots")
async def get_simulation_plots(
    simulation_id: str,
    organization_id: str,
    current_user: User = Depends(get_current_user)
):
    """Get simulation plot URLs"""
    
    # Validate organization access
    await validate_organization_access(current_user, organization_id)
    
    # Generate plot URLs
    plot_urls = {
        "what_if_analysis": f"/storage/plots/{organization_id}/simulations/{simulation_id}/what_if_analysis.png",
        "tornado_analysis": f"/storage/plots/{organization_id}/simulations/{simulation_id}/tornado_analysis.png"
    }
    
    return {
        "simulation_id": simulation_id,
        "organization_id": organization_id,
        "plots": plot_urls
    }

@router.get("/organization/{organization_id}/history")
async def get_simulation_history(
    organization_id: str,
    limit: int = 10,
    offset: int = 0,
    current_user: User = Depends(get_current_user)
):
    """Get simulation history for organization"""
    
    # Validate organization access
    await validate_organization_access(current_user, organization_id)
    
    # Get simulation history
    clickhouse_client = get_clickhouse_client()
    
    query = f"""
        SELECT 
            simulation_id,
            count(DISTINCT scenario_name) as scenarios_count,
            sum(products_count) as total_products,
            avg(avg_revenue_change_pct) as avg_revenue_change,
            avg(avg_profit_change_pct) as avg_profit_change,
            max(event_date) as last_updated
        FROM simulation_summaries
        WHERE organization_id = '{organization_id}'
        GROUP BY simulation_id
        ORDER BY last_updated DESC
        LIMIT {limit} OFFSET {offset}
    """
    
    results = clickhouse_client.execute(query)
    
    simulations = []
    for row in results:
        simulation = {
            "simulation_id": row[0],
            "scenarios_count": row[1],
            "total_products": row[2],
            "avg_revenue_change": row[3],
            "avg_profit_change": row[4],
            "last_updated": row[5]
        }
        simulations.append(simulation)
    
    return {
        "organization_id": organization_id,
        "simulations": simulations,
        "total_count": len(simulations)
    }

async def run_simulation_worker(
    organization_id: str,
    product_ids: List[str],
    price_scenarios: List[Dict],
    simulation_id: str
):
    """Run simulation worker in background"""
    
    nats_client = await get_nats_client()
    
    # Publish simulation request
    await publish_event(
        nats_client,
        "sim.what_if",
        {
            "organization_id": organization_id,
            "product_ids": product_ids,
            "price_scenarios": price_scenarios,
            "simulation_id": simulation_id
        }
    )
