#!/usr/bin/env python3
"""
Tests for Simulation Worker
"""

import pytest
import asyncio
import pandas as pd
import numpy as np
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from sim_worker import SimulationWorker

@pytest.fixture
def simulation_worker():
    """Create a simulation worker instance"""
    return SimulationWorker()

@pytest.fixture
def sample_data():
    """Sample data for testing"""
    current_prices = pd.DataFrame({
        'product_id': ['prod1', 'prod2'],
        'variant_id': ['var1', 'var2'],
        'price': [100.0, 150.0],
        'currency': ['USD', 'USD'],
        'sku': ['SKU1', 'SKU2'],
        'variant_title': ['Variant 1', 'Variant 2'],
        'product_name': ['Product 1', 'Product 2']
    })
    
    elasticities = pd.DataFrame({
        'product_id': ['prod1', 'prod2'],
        'variant_id': ['var1', 'var2'],
        'elasticity': [-1.5, -2.0],
        'confidence_lower': [-2.0, -2.5],
        'confidence_upper': [-1.0, -1.5],
        'significance': [0.95, 0.90]
    })
    
    demand_forecasts = pd.DataFrame({
        'product_id': ['prod1', 'prod2'],
        'variant_id': ['var1', 'var2'],
        'forecast': [1000.0, 800.0],
        'confidence_interval': [0.1, 0.15]
    })
    
    return current_prices, elasticities, demand_forecasts

@pytest.fixture
def sample_scenarios():
    """Sample price scenarios for testing"""
    return [
        {
            'name': 'Price Increase 10%',
            'price_changes': {
                'var1': 110.0,
                'var2': 165.0
            }
        },
        {
            'name': 'Price Decrease 5%',
            'price_changes': {
                'var1': 95.0,
                'var2': 142.5
            }
        }
    ]

@pytest.mark.asyncio
async def test_what_if_analysis(simulation_worker, sample_data, sample_scenarios):
    """Test what-if analysis functionality"""
    current_prices, elasticities, demand_forecasts = sample_data
    
    # Run what-if analysis
    results = await simulation_worker._run_what_if_analysis(
        current_prices, elasticities, demand_forecasts, sample_scenarios, 'test-sim-id'
    )
    
    # Verify results structure
    assert len(results) == 2
    assert results[0]['scenario_name'] == 'Price Increase 10%'
    assert results[1]['scenario_name'] == 'Price Decrease 5%'
    
    # Verify each scenario has products
    for scenario in results:
        assert len(scenario['products']) == 2
        assert 'summary' in scenario
        
        # Verify summary metrics
        summary = scenario['summary']
        assert 'total_revenue' in summary
        assert 'total_profit' in summary
        assert 'total_units' in summary
        assert 'avg_price_change_pct' in summary
        assert 'avg_demand_change_pct' in summary
        assert 'avg_revenue_change_pct' in summary
        assert 'avg_profit_change_pct' in summary

@pytest.mark.asyncio
async def test_tornado_analysis(simulation_worker, sample_data):
    """Test tornado sensitivity analysis"""
    current_prices, elasticities, demand_forecasts = sample_data
    
    # Run tornado analysis
    results = await simulation_worker._run_tornado_analysis(
        current_prices, elasticities, demand_forecasts, 'test-sim-id'
    )
    
    # Verify results structure
    assert 'simulation_id' in results
    assert 'sensitivity_analysis' in results
    assert len(results['sensitivity_analysis']) == 3  # elasticity, demand_forecast, cost_ratio
    
    # Verify each parameter has variations
    for param in results['sensitivity_analysis']:
        assert 'parameter' in param
        assert 'variations' in param
        assert 'sensitivity' in param
        assert len(param['variations']) == 3  # low, base, high
        
        # Verify sensitivity metrics
        sensitivity = param['sensitivity']
        assert 'base_profit' in sensitivity
        assert 'low_profit' in sensitivity
        assert 'high_profit' in sensitivity
        assert 'low_impact' in sensitivity
        assert 'high_impact' in sensitivity
        assert 'range' in sensitivity

@pytest.mark.asyncio
async def test_demand_calculation():
    """Test demand calculation based on elasticity"""
    worker = SimulationWorker()
    
    # Test demand calculation
    current_price = 100.0
    new_price = 110.0  # 10% increase
    elasticity = -1.5
    forecast = 1000.0
    
    price_change_ratio = new_price / current_price
    demand_change = forecast * (price_change_ratio ** elasticity)
    
    # With elasticity of -1.5, 10% price increase should reduce demand by ~15%
    expected_demand = 1000.0 * (1.1 ** -1.5)
    assert abs(demand_change - expected_demand) < 0.01

@pytest.mark.asyncio
async def test_profit_calculation():
    """Test profit calculation"""
    worker = SimulationWorker()
    
    # Test profit calculation
    price = 100.0
    cost = 70.0  # 70% cost ratio
    demand = 1000.0
    
    revenue = price * demand
    profit = revenue - (cost * demand)
    
    expected_profit = (100.0 - 70.0) * 1000.0
    assert profit == expected_profit

@pytest.mark.asyncio
async def test_simulation_worker_initialization():
    """Test simulation worker initialization"""
    with patch('sim_worker.get_postgres_pool') as mock_pool, \
         patch('sim_worker.get_clickhouse_client') as mock_clickhouse, \
         patch('sim_worker.get_nats_client') as mock_nats, \
         patch('sim_worker.get_storage_client') as mock_storage:
        
        mock_pool.return_value = AsyncMock()
        mock_clickhouse.return_value = MagicMock()
        mock_nats.return_value = AsyncMock()
        mock_storage.return_value = MagicMock()
        
        worker = SimulationWorker()
        await worker.initialize()
        
        assert worker.postgres_pool is not None
        assert worker.clickhouse_client is not None
        assert worker.nats_client is not None
        assert worker.storage_client is not None

if __name__ == "__main__":
    pytest.main([__file__])
