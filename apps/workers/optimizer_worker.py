#!/usr/bin/env python3
"""
Optimizer Worker - Handles price optimization using OR-Tools
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any, Tuple
import pandas as pd
import numpy as np
from ortools.linear_solver import pywraplp
from ortools.sat.python import cp_model
import uuid

# Add the workers directory to the path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from shared.models import RecommendationData, OptimizationConstraint, DataValidationError
from shared.database import get_postgres_pool, get_clickhouse_client
from shared.messaging import get_nats_client, publish_event, EVENT_SUBJECTS
from shared.storage import get_storage_client
from shared.config import get_config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class OptimizerWorker:
    """Handles price optimization using OR-Tools"""
    
    def __init__(self):
        self.config = get_config()
        self.postgres_pool = None
        self.clickhouse_client = None
        self.nats_client = None
        self.storage_client = None
        
    async def initialize(self):
        """Initialize database connections and messaging"""
        logger.info("Initializing Optimizer Worker...")
        
        # Initialize database connections
        self.postgres_pool = await get_postgres_pool()
        self.clickhouse_client = get_clickhouse_client()
        
        # Initialize messaging
        self.nats_client = await get_nats_client()
        
        # Initialize storage client
        self.storage_client = get_storage_client()
        
        logger.info("Optimizer Worker initialized successfully")
    
    async def process_optimization(self, organization_id: str, product_ids: Optional[List[str]] = None, 
                                 optimization_id: Optional[str] = None):
        """Process price optimization for products"""
        logger.info(f"Starting price optimization for organization {organization_id}")
        
        if not optimization_id:
            optimization_id = str(uuid.uuid4())
        
        try:
            # Get current prices and constraints
            current_prices = await self._get_current_prices(organization_id, product_ids)
            constraints = await self._get_optimization_constraints(organization_id, product_ids)
            elasticities = await self._get_elasticities(organization_id, product_ids)
            demand_forecasts = await self._get_demand_forecasts(organization_id, product_ids)
            
            if not current_prices:
                logger.warning("No current prices available for optimization")
                return
            
            # Run optimization
            optimization_results = await self._run_optimization(
                current_prices, constraints, elasticities, demand_forecasts, 
                organization_id, optimization_id
            )
            
            # Store results in PostgreSQL
            await self._store_optimization_results(optimization_results)
            
            # Store results in ClickHouse
            await self._store_optimization_events(optimization_results)
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['OPTIMIZE_COMPLETED'],
                {
                    "organization_id": organization_id,
                    "optimization_id": optimization_id,
                    "product_ids": product_ids,
                    "results_count": len(optimization_results),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"Price optimization completed for organization {organization_id}")
            
        except Exception as e:
            logger.error(f"Price optimization failed: {str(e)}")
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['OPTIMIZE_FAILED'],
                {
                    "organization_id": organization_id,
                    "optimization_id": optimization_id,
                    "product_ids": product_ids,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            raise
    
    async def _get_current_prices(self, organization_id: str, product_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Get current prices for products"""
        logger.info("Fetching current prices...")
        
        query = f"""
            SELECT 
                p.product_id,
                p.variant_id,
                p.price,
                p.currency,
                v.sku,
                v.title as variant_title,
                pr.name as product_name
            FROM catalog.prices p
            JOIN catalog.variants v ON p.organization_id = v.organization_id 
                AND p.product_id = v.product_id AND p.variant_id = v.variant_id
            JOIN catalog.products pr ON p.organization_id = pr.organization_id 
                AND p.product_id = pr.product_id
            WHERE p.organization_id = '{organization_id}'
                AND p.effective_date = (
                    SELECT MAX(effective_date) 
                    FROM catalog.prices 
                    WHERE organization_id = '{organization_id}' 
                        AND product_id = p.product_id 
                        AND variant_id = p.variant_id
                )
        """
        
        if product_ids:
            product_list = "', '".join(product_ids)
            query += f" AND p.product_id IN ('{product_list}')"
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        df = pd.DataFrame(result, columns=['product_id', 'variant_id', 'price', 'currency', 'sku', 'variant_title', 'product_name'])
        df['price'] = pd.to_numeric(df['price'])
        
        logger.info(f"Retrieved {len(df)} current price records")
        return df
    
    async def _get_optimization_constraints(self, organization_id: str, product_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Get optimization constraints"""
        logger.info("Fetching optimization constraints...")
        
        query = f"""
            SELECT 
                constraint_id,
                name,
                constraint_type,
                product_id,
                variant_id,
                value,
                unit,
                is_active
            FROM optimization.constraints
            WHERE organization_id = '{organization_id}'
                AND is_active = true
        """
        
        if product_ids:
            product_list = "', '".join(product_ids)
            query += f" AND (product_id IS NULL OR product_id IN ('{product_list}'))"
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        df = pd.DataFrame(result, columns=['constraint_id', 'name', 'constraint_type', 'product_id', 'variant_id', 'value', 'unit', 'is_active'])
        df['value'] = pd.to_numeric(df['value'])
        
        logger.info(f"Retrieved {len(df)} constraint records")
        return df
    
    async def _get_elasticities(self, organization_id: str, product_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Get price elasticities"""
        logger.info("Fetching price elasticities...")
        
        query = f"""
            SELECT 
                product_id,
                variant_id,
                elasticity,
                confidence_lower,
                confidence_upper,
                significance,
                sample_size
            FROM modeling.elasticities
            WHERE organization_id = '{organization_id}'
        """
        
        if product_ids:
            product_list = "', '".join(product_ids)
            query += f" AND product_id IN ('{product_list}')"
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        df = pd.DataFrame(result, columns=['product_id', 'variant_id', 'elasticity', 'confidence_lower', 'confidence_upper', 'significance', 'sample_size'])
        df['elasticity'] = pd.to_numeric(df['elasticity'])
        df['confidence_lower'] = pd.to_numeric(df['confidence_lower'])
        df['confidence_upper'] = pd.to_numeric(df['confidence_upper'])
        df['significance'] = pd.to_numeric(df['significance'])
        df['sample_size'] = pd.to_numeric(df['sample_size'])
        
        logger.info(f"Retrieved {len(df)} elasticity records")
        return df
    
    async def _get_demand_forecasts(self, organization_id: str, product_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Get demand forecasts"""
        logger.info("Fetching demand forecasts...")
        
        query = f"""
            SELECT 
                product_id,
                variant_id,
                forecast,
                confidence_interval
            FROM modeling.demand_models
            WHERE organization_id = '{organization_id}'
        """
        
        if product_ids:
            product_list = "', '".join(product_ids)
            query += f" AND product_id IN ('{product_list}')"
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        df = pd.DataFrame(result, columns=['product_id', 'variant_id', 'forecast', 'confidence_interval'])
        df['forecast'] = pd.to_numeric(df['forecast'])
        
        logger.info(f"Retrieved {len(df)} demand forecast records")
        return df
    
    async def _run_optimization(self, current_prices: pd.DataFrame, constraints: pd.DataFrame, 
                              elasticities: pd.DataFrame, demand_forecasts: pd.DataFrame,
                              organization_id: str, optimization_id: str) -> List[Dict]:
        """Run price optimization using OR-Tools"""
        logger.info("Running price optimization...")
        
        # Merge data
        optimization_data = current_prices.merge(
            elasticities, on=['product_id', 'variant_id'], how='left'
        ).merge(
            demand_forecasts, on=['product_id', 'variant_id'], how='left'
        )
        
        # Fill missing values
        optimization_data['elasticity'] = optimization_data['elasticity'].fillna(-1.0)  # Default elasticity
        optimization_data['forecast'] = optimization_data['forecast'].fillna(optimization_data['price'] * 10)  # Default forecast
        
        # Create optimization model
        solver = pywraplp.Solver.CreateSolver('GLOP')
        if not solver:
            logger.error("Failed to create solver")
            return []
        
        # Decision variables: new prices
        price_vars = {}
        for idx, row in optimization_data.iterrows():
            key = (row['product_id'], row['variant_id'])
            price_vars[key] = solver.NumVar(0, 10000, f'price_{key[0]}_{key[1]}')
        
        # Objective: maximize total profit
        objective = solver.Objective()
        for idx, row in optimization_data.iterrows():
            key = (row['product_id'], row['variant_id'])
            current_price = row['price']
            elasticity = row['elasticity']
            forecast = row['forecast']
            
            # Demand function: Q = Q0 * (P/P0)^elasticity
            # Revenue = P * Q = P * Q0 * (P/P0)^elasticity
            # Profit = Revenue - Cost (assuming cost is 70% of current price)
            cost = current_price * 0.7
            
            # Linear approximation for small price changes
            price_var = price_vars[key]
            price_change_ratio = price_var / current_price
            
            # Demand change based on elasticity
            demand_change = forecast * (price_change_ratio ** elasticity)
            
            # Revenue = new_price * demand
            revenue = price_var * demand_change
            
            # Profit = revenue - cost * demand
            profit = revenue - cost * demand_change
            
            objective.SetCoefficient(price_var, profit.coefficient())
        
        objective.SetMaximization()
        
        # Add constraints
        constraint_violations = {}
        
        # Price constraints
        for idx, row in optimization_data.iterrows():
            key = (row['product_id'], row['variant_id'])
            current_price = row['price']
            price_var = price_vars[key]
            
            # MAP (Minimum Advertised Price) constraint
            map_constraints = constraints[
                (constraints['constraint_type'] == 'min_price') & 
                ((constraints['product_id'].isna()) | (constraints['product_id'] == row['product_id'])) &
                ((constraints['variant_id'].isna()) | (constraints['variant_id'] == row['variant_id']))
            ]
            
            if not map_constraints.empty:
                min_price = map_constraints['value'].max()
                constraint = solver.Constraint(min_price, solver.infinity())
                constraint.SetCoefficient(price_var, 1)
                constraint_violations[f'map_{key}'] = False
            
            # Maximum price constraint
            max_constraints = constraints[
                (constraints['constraint_type'] == 'max_price') & 
                ((constraints['product_id'].isna()) | (constraints['product_id'] == row['product_id'])) &
                ((constraints['variant_id'].isna()) | (constraints['variant_id'] == row['variant_id']))
            ]
            
            if not max_constraints.empty:
                max_price = max_constraints['value'].min()
                constraint = solver.Constraint(0, max_price)
                constraint.SetCoefficient(price_var, 1)
                constraint_violations[f'max_price_{key}'] = False
            
            # Price change constraints
            change_constraints = constraints[
                (constraints['constraint_type'] == 'max_change') & 
                ((constraints['product_id'].isna()) | (constraints['product_id'] == row['product_id'])) &
                ((constraints['variant_id'].isna()) | (constraints['variant_id'] == row['variant_id']))
            ]
            
            if not change_constraints.empty:
                max_change_pct = change_constraints['value'].min() / 100
                min_allowed = current_price * (1 - max_change_pct)
                max_allowed = current_price * (1 + max_change_pct)
                
                constraint = solver.Constraint(min_allowed, max_allowed)
                constraint.SetCoefficient(price_var, 1)
                constraint_violations[f'change_limit_{key}'] = False
            
            # Minimum margin constraint
            margin_constraints = constraints[
                (constraints['constraint_type'] == 'min_margin') & 
                ((constraints['product_id'].isna()) | (constraints['product_id'] == row['product_id'])) &
                ((constraints['variant_id'].isna()) | (constraints['variant_id'] == row['variant_id']))
            ]
            
            if not margin_constraints.empty:
                min_margin_pct = margin_constraints['value'].min() / 100
                cost = current_price * 0.7  # Assume 70% cost
                min_price_for_margin = cost / (1 - min_margin_pct)
                
                constraint = solver.Constraint(min_price_for_margin, solver.infinity())
                constraint.SetCoefficient(price_var, 1)
                constraint_violations[f'min_margin_{key}'] = False
        
        # Solve the optimization problem
        status = solver.Solve()
        
        if status != pywraplp.Solver.OPTIMAL:
            logger.warning("Optimization problem could not be solved optimally")
            return []
        
        # Extract results
        optimization_results = []
        for idx, row in optimization_data.iterrows():
            key = (row['product_id'], row['variant_id'])
            current_price = row['price']
            recommended_price = price_vars[key].solution_value()
            
            # Calculate metrics
            elasticity = row['elasticity']
            forecast = row['forecast']
            cost = current_price * 0.7
            
            # Current metrics
            current_demand = forecast
            current_revenue = current_price * current_demand
            current_profit = current_revenue - cost * current_demand
            
            # Projected metrics
            price_change_ratio = recommended_price / current_price
            projected_demand = forecast * (price_change_ratio ** elasticity)
            projected_revenue = recommended_price * projected_demand
            projected_profit = projected_revenue - cost * projected_demand
            
            # Calculate confidence based on elasticity significance
            elasticity_row = elasticities[
                (elasticities['product_id'] == row['product_id']) & 
                (elasticities['variant_id'] == row['variant_id'])
            ]
            
            confidence = 0.5  # Default confidence
            if not elasticity_row.empty:
                confidence = elasticity_row.iloc[0]['significance']
            
            # Generate reason codes
            reason_codes = self._generate_reason_codes(
                current_price, recommended_price, elasticity, forecast, constraints, key
            )
            
            # Check constraint violations
            constraints_violated = []
            for constraint_name, violated in constraint_violations.items():
                if violated:
                    constraints_violated.append(constraint_name)
            
            result = {
                'organization_id': organization_id,
                'recommendation_id': str(uuid.uuid4()),
                'product_id': row['product_id'],
                'variant_id': row['variant_id'],
                'current_price': current_price,
                'recommended_price': recommended_price,
                'current_revenue': current_revenue,
                'current_profit': current_profit,
                'projected_revenue': projected_revenue,
                'projected_profit': projected_profit,
                'confidence': confidence,
                'reason_codes': reason_codes,
                'constraints_violated': constraints_violated,
                'created_at': datetime.now(timezone.utc),
                'updated_at': datetime.now(timezone.utc)
            }
            
            optimization_results.append(result)
        
        logger.info(f"Optimization completed with {len(optimization_results)} recommendations")
        return optimization_results
    
    def _generate_reason_codes(self, current_price: float, recommended_price: float, 
                             elasticity: float, forecast: float, constraints: pd.DataFrame, 
                             key: Tuple[str, str]) -> List[str]:
        """Generate reason codes for price recommendations"""
        reason_codes = []
        
        price_change_pct = (recommended_price - current_price) / current_price * 100
        
        # Elasticity-based reasons
        if elasticity < -1.5:
            reason_codes.append("HIGH_ELASTICITY")
        elif elasticity > -0.5:
            reason_codes.append("LOW_ELASTICITY")
        
        # Price change reasons
        if price_change_pct > 10:
            reason_codes.append("SIGNIFICANT_INCREASE")
        elif price_change_pct < -10:
            reason_codes.append("SIGNIFICANT_DECREASE")
        elif abs(price_change_pct) < 2:
            reason_codes.append("MINOR_ADJUSTMENT")
        
        # Demand-based reasons
        if forecast > current_price * 20:  # High demand
            reason_codes.append("HIGH_DEMAND")
        elif forecast < current_price * 5:  # Low demand
            reason_codes.append("LOW_DEMAND")
        
        # Constraint-based reasons
        product_constraints = constraints[
            (constraints['product_id'] == key[0]) | (constraints['product_id'].isna())
        ]
        
        if not product_constraints.empty:
            if any(product_constraints['constraint_type'] == 'min_price'):
                reason_codes.append("MAP_CONSTRAINED")
            if any(product_constraints['constraint_type'] == 'max_change'):
                reason_codes.append("CHANGE_LIMITED")
            if any(product_constraints['constraint_type'] == 'min_margin'):
                reason_codes.append("MARGIN_PROTECTED")
        
        return reason_codes
    
    async def _store_optimization_results(self, optimization_results: List[Dict]):
        """Store optimization results in PostgreSQL"""
        logger.info("Storing optimization results in PostgreSQL...")
        
        if not optimization_results:
            return
        
        async with self.postgres_pool.acquire() as conn:
            for result in optimization_results:
                await conn.execute("""
                    INSERT INTO optimization.recommendations (
                        organization_id, recommendation_id, product_id, variant_id,
                        current_price, recommended_price, current_revenue, current_profit,
                        projected_revenue, projected_profit, confidence, reason_codes,
                        constraints_violated, created_at, updated_at
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
                    ON CONFLICT (organization_id, recommendation_id)
                    DO UPDATE SET
                        current_price = EXCLUDED.current_price,
                        recommended_price = EXCLUDED.recommended_price,
                        current_revenue = EXCLUDED.current_revenue,
                        current_profit = EXCLUDED.current_profit,
                        projected_revenue = EXCLUDED.projected_revenue,
                        projected_profit = EXCLUDED.projected_profit,
                        confidence = EXCLUDED.confidence,
                        reason_codes = EXCLUDED.reason_codes,
                        constraints_violated = EXCLUDED.constraints_violated,
                        updated_at = EXCLUDED.updated_at
                """, *result.values())
        
        logger.info(f"Stored {len(optimization_results)} optimization results")
    
    async def _store_optimization_events(self, optimization_results: List[Dict]):
        """Store optimization events in ClickHouse"""
        logger.info("Storing optimization events in ClickHouse...")
        
        if not optimization_results:
            return
        
        # Prepare data for ClickHouse
        events_data = []
        for result in optimization_results:
            event_record = {
                'organization_id': result['organization_id'],
                'recommendation_id': result['recommendation_id'],
                'product_id': result['product_id'],
                'variant_id': result['variant_id'],
                'current_price': result['current_price'],
                'recommended_price': result['recommended_price'],
                'price_change': result['recommended_price'] - result['current_price'],
                'price_change_pct': ((result['recommended_price'] - result['current_price']) / result['current_price']) * 100,
                'current_revenue': result['current_revenue'],
                'current_profit': result['current_profit'],
                'projected_revenue': result['projected_revenue'],
                'projected_profit': result['projected_profit'],
                'revenue_uplift': result['projected_revenue'] - result['current_revenue'],
                'profit_uplift': result['projected_profit'] - result['current_profit'],
                'confidence': result['confidence'],
                'reason_codes': ','.join(result['reason_codes']),
                'constraints_violated': ','.join(result['constraints_violated']),
                'event_date': datetime.now(timezone.utc).date().isoformat(),
                'created_at': datetime.now(timezone.utc).isoformat()
            }
            events_data.append(event_record)
        
        # Insert into ClickHouse
        if events_data:
            self.clickhouse_client.insert('optimization_events', events_data)
            logger.info(f"Stored {len(events_data)} optimization events")
    
    async def listen_for_messages(self):
        """Listen for NATS messages"""
        logger.info("Starting to listen for optimization messages...")
        
        async def handle_optimization_request(msg):
            data = json.loads(msg.data.decode())
            await self.process_optimization(
                data['organization_id'],
                data.get('product_ids'),
                data.get('optimization_id')
            )
        
        # Subscribe to NATS subjects
        await self.nats_client.subscribe(EVENT_SUBJECTS['OPTIMIZE_RUN'], cb=handle_optimization_request)
        
        logger.info("Listening for optimization messages...")
        
        # Keep the worker running
        while True:
            await asyncio.sleep(1)

async def main():
    """Main entry point"""
    worker = OptimizerWorker()
    await worker.initialize()
    await worker.listen_for_messages()

if __name__ == "__main__":
    asyncio.run(main())
