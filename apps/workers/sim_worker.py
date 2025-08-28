#!/usr/bin/env python3
"""
Simulation Worker - Handles what-if analysis and tornado sensitivity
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
from scipy import stats
import matplotlib.pyplot as plt
import seaborn as sns
import uuid

# Add the workers directory to the path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from shared.models import DataValidationError
from shared.database import get_postgres_pool, get_clickhouse_client
from shared.messaging import get_nats_client, publish_event, EVENT_SUBJECTS
from shared.storage import get_storage_client
from shared.config import get_config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class SimulationWorker:
    """Handles what-if analysis and tornado sensitivity"""
    
    def __init__(self):
        self.config = get_config()
        self.postgres_pool = None
        self.clickhouse_client = None
        self.nats_client = None
        self.storage_client = None
        
    async def initialize(self):
        """Initialize database connections and messaging"""
        logger.info("Initializing Simulation Worker...")
        
        # Initialize database connections
        self.postgres_pool = await get_postgres_pool()
        self.clickhouse_client = get_clickhouse_client()
        
        # Initialize messaging
        self.nats_client = await get_nats_client()
        
        # Initialize storage client
        self.storage_client = get_storage_client()
        
        logger.info("Simulation Worker initialized successfully")
    
    async def process_what_if_analysis(self, organization_id: str, product_ids: List[str], 
                                     price_scenarios: List[Dict], simulation_id: Optional[str] = None):
        """Process what-if analysis for price scenarios"""
        logger.info(f"Starting what-if analysis for organization {organization_id}")
        
        if not simulation_id:
            simulation_id = str(uuid.uuid4())
        
        try:
            # Get current data
            current_prices = await self._get_current_prices(organization_id, product_ids)
            elasticities = await self._get_elasticities(organization_id, product_ids)
            demand_forecasts = await self._get_demand_forecasts(organization_id, product_ids)
            
            if not current_prices:
                logger.warning("No current prices available for simulation")
                return
            
            # Run what-if analysis
            simulation_results = await self._run_what_if_analysis(
                current_prices, elasticities, demand_forecasts, price_scenarios, simulation_id
            )
            
            # Generate tornado analysis
            tornado_results = await self._run_tornado_analysis(
                current_prices, elasticities, demand_forecasts, simulation_id
            )
            
            # Store results
            await self._store_simulation_results(simulation_results, tornado_results, organization_id, simulation_id)
            
            # Generate visualizations
            await self._generate_simulation_plots(simulation_results, tornado_results, organization_id, simulation_id)
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                "sim.completed",
                {
                    "organization_id": organization_id,
                    "simulation_id": simulation_id,
                    "product_ids": product_ids,
                    "scenarios_count": len(price_scenarios),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"What-if analysis completed for organization {organization_id}")
            
        except Exception as e:
            logger.error(f"What-if analysis failed: {str(e)}")
            await publish_event(
                self.nats_client,
                "sim.failed",
                {
                    "organization_id": organization_id,
                    "simulation_id": simulation_id,
                    "product_ids": product_ids,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            raise
    
    async def _get_current_prices(self, organization_id: str, product_ids: List[str]) -> pd.DataFrame:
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
                AND p.product_id = ANY($1)
                AND p.effective_date = (
                    SELECT MAX(effective_date) 
                    FROM catalog.prices 
                    WHERE organization_id = '{organization_id}' 
                        AND product_id = p.product_id 
                        AND variant_id = p.variant_id
                )
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query, product_ids)
        
        df = pd.DataFrame(result, columns=['product_id', 'variant_id', 'price', 'currency', 'sku', 'variant_title', 'product_name'])
        df['price'] = pd.to_numeric(df['price'])
        
        logger.info(f"Retrieved {len(df)} current price records")
        return df
    
    async def _get_elasticities(self, organization_id: str, product_ids: List[str]) -> pd.DataFrame:
        """Get price elasticities"""
        logger.info("Fetching price elasticities...")
        
        query = f"""
            SELECT 
                product_id,
                variant_id,
                elasticity,
                confidence_lower,
                confidence_upper,
                significance
            FROM modeling.elasticities
            WHERE organization_id = '{organization_id}'
                AND product_id = ANY($1)
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query, product_ids)
        
        df = pd.DataFrame(result, columns=['product_id', 'variant_id', 'elasticity', 'confidence_lower', 'confidence_upper', 'significance'])
        df['elasticity'] = pd.to_numeric(df['elasticity'])
        df['confidence_lower'] = pd.to_numeric(df['confidence_lower'])
        df['confidence_upper'] = pd.to_numeric(df['confidence_upper'])
        df['significance'] = pd.to_numeric(df['significance'])
        
        logger.info(f"Retrieved {len(df)} elasticity records")
        return df
    
    async def _get_demand_forecasts(self, organization_id: str, product_ids: List[str]) -> pd.DataFrame:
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
                AND product_id = ANY($1)
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query, product_ids)
        
        df = pd.DataFrame(result, columns=['product_id', 'variant_id', 'forecast', 'confidence_interval'])
        df['forecast'] = pd.to_numeric(df['forecast'])
        
        logger.info(f"Retrieved {len(df)} demand forecast records")
        return df
    
    async def _run_what_if_analysis(self, current_prices: pd.DataFrame, elasticities: pd.DataFrame, 
                                  demand_forecasts: pd.DataFrame, price_scenarios: List[Dict], 
                                  simulation_id: str) -> List[Dict]:
        """Run what-if analysis for price scenarios"""
        logger.info("Running what-if analysis...")
        
        # Merge data
        simulation_data = current_prices.merge(
            elasticities, on=['product_id', 'variant_id'], how='left'
        ).merge(
            demand_forecasts, on=['product_id', 'variant_id'], how='left'
        )
        
        # Fill missing values
        simulation_data['elasticity'] = simulation_data['elasticity'].fillna(-1.0)
        simulation_data['forecast'] = simulation_data['forecast'].fillna(simulation_data['price'] * 10)
        
        simulation_results = []
        
        for scenario_idx, scenario in enumerate(price_scenarios):
            scenario_name = scenario.get('name', f'Scenario {scenario_idx + 1}')
            price_changes = scenario.get('price_changes', {})
            
            scenario_results = {
                'simulation_id': simulation_id,
                'scenario_name': scenario_name,
                'scenario_index': scenario_idx,
                'products': []
            }
            
            total_revenue = 0
            total_profit = 0
            total_units = 0
            
            for _, row in simulation_data.iterrows():
                variant_id = row['variant_id']
                current_price = row['price']
                elasticity = row['elasticity']
                forecast = row['forecast']
                cost = current_price * 0.7  # Assume 70% cost
                
                # Get price change for this variant
                new_price = price_changes.get(variant_id, current_price)
                price_change_ratio = new_price / current_price
                
                # Calculate demand change based on elasticity
                demand_change = forecast * (price_change_ratio ** elasticity)
                
                # Calculate metrics
                revenue = new_price * demand_change
                profit = revenue - cost * demand_change
                
                product_result = {
                    'product_id': row['product_id'],
                    'variant_id': variant_id,
                    'product_name': row['product_name'],
                    'variant_title': row['variant_title'],
                    'current_price': current_price,
                    'new_price': new_price,
                    'price_change_pct': ((new_price - current_price) / current_price) * 100,
                    'current_demand': forecast,
                    'new_demand': demand_change,
                    'demand_change_pct': ((demand_change - forecast) / forecast) * 100,
                    'current_revenue': current_price * forecast,
                    'new_revenue': revenue,
                    'revenue_change_pct': ((revenue - (current_price * forecast)) / (current_price * forecast)) * 100,
                    'current_profit': (current_price * forecast) - (cost * forecast),
                    'new_profit': profit,
                    'profit_change_pct': ((profit - ((current_price * forecast) - (cost * forecast))) / ((current_price * forecast) - (cost * forecast))) * 100
                }
                
                scenario_results['products'].append(product_result)
                
                total_revenue += revenue
                total_profit += profit
                total_units += demand_change
            
            scenario_results['summary'] = {
                'total_revenue': total_revenue,
                'total_profit': total_profit,
                'total_units': total_units,
                'avg_price_change_pct': np.mean([p['price_change_pct'] for p in scenario_results['products']]),
                'avg_demand_change_pct': np.mean([p['demand_change_pct'] for p in scenario_results['products']]),
                'avg_revenue_change_pct': np.mean([p['revenue_change_pct'] for p in scenario_results['products']]),
                'avg_profit_change_pct': np.mean([p['profit_change_pct'] for p in scenario_results['products']])
            }
            
            simulation_results.append(scenario_results)
        
        logger.info(f"What-if analysis completed with {len(simulation_results)} scenarios")
        return simulation_results
    
    async def _run_tornado_analysis(self, current_prices: pd.DataFrame, elasticities: pd.DataFrame, 
                                  demand_forecasts: pd.DataFrame, simulation_id: str) -> Dict:
        """Run tornado sensitivity analysis"""
        logger.info("Running tornado sensitivity analysis...")
        
        # Merge data
        tornado_data = current_prices.merge(
            elasticities, on=['product_id', 'variant_id'], how='left'
        ).merge(
            demand_forecasts, on=['product_id', 'variant_id'], how='left'
        )
        
        # Fill missing values
        tornado_data['elasticity'] = tornado_data['elasticity'].fillna(-1.0)
        tornado_data['forecast'] = tornado_data['forecast'].fillna(tornado_data['price'] * 10)
        
        tornado_results = {
            'simulation_id': simulation_id,
            'sensitivity_analysis': []
        }
        
        # Define sensitivity parameters
        sensitivity_params = {
            'elasticity': {'base': -1.0, 'low': -2.0, 'high': -0.5},
            'demand_forecast': {'base': 1.0, 'low': 0.8, 'high': 1.2},
            'cost_ratio': {'base': 0.7, 'low': 0.6, 'high': 0.8}
        }
        
        for param_name, param_values in sensitivity_params.items():
            param_sensitivity = {
                'parameter': param_name,
                'variations': []
            }
            
            for variation in ['low', 'base', 'high']:
                variation_value = param_values[variation]
                
                total_profit = 0
                for _, row in tornado_data.iterrows():
                    current_price = row['price']
                    elasticity = row['elasticity']
                    forecast = row['forecast']
                    
                    # Apply variation
                    if param_name == 'elasticity':
                        elasticity = variation_value
                    elif param_name == 'demand_forecast':
                        forecast = forecast * variation_value
                    elif param_name == 'cost_ratio':
                        cost = current_price * variation_value
                    else:
                        cost = current_price * 0.7
                    
                    if param_name != 'cost_ratio':
                        cost = current_price * 0.7
                    
                    # Calculate profit
                    profit = (current_price * forecast) - (cost * forecast)
                    total_profit += profit
                
                param_sensitivity['variations'].append({
                    'variation': variation,
                    'value': variation_value,
                    'total_profit': total_profit
                })
            
            # Calculate sensitivity
            base_profit = next(v['total_profit'] for v in param_sensitivity['variations'] if v['variation'] == 'base')
            low_profit = next(v['total_profit'] for v in param_sensitivity['variations'] if v['variation'] == 'low')
            high_profit = next(v['total_profit'] for v in param_sensitivity['variations'] if v['variation'] == 'high')
            
            param_sensitivity['sensitivity'] = {
                'base_profit': base_profit,
                'low_profit': low_profit,
                'high_profit': high_profit,
                'low_impact': ((low_profit - base_profit) / base_profit) * 100,
                'high_impact': ((high_profit - base_profit) / base_profit) * 100,
                'range': abs(high_profit - low_profit)
            }
            
            tornado_results['sensitivity_analysis'].append(param_sensitivity)
        
        # Sort by impact range
        tornado_results['sensitivity_analysis'].sort(
            key=lambda x: x['sensitivity']['range'], reverse=True
        )
        
        logger.info("Tornado sensitivity analysis completed")
        return tornado_results
    
    async def _store_simulation_results(self, simulation_results: List[Dict], tornado_results: Dict, 
                                      organization_id: str, simulation_id: str):
        """Store simulation results"""
        logger.info("Storing simulation results...")
        
        # Store in ClickHouse for analytics
        events_data = []
        
        for scenario in simulation_results:
            for product in scenario['products']:
                event_record = {
                    'organization_id': organization_id,
                    'simulation_id': simulation_id,
                    'scenario_name': scenario['scenario_name'],
                    'scenario_index': scenario['scenario_index'],
                    'product_id': product['product_id'],
                    'variant_id': product['variant_id'],
                    'current_price': product['current_price'],
                    'new_price': product['new_price'],
                    'price_change_pct': product['price_change_pct'],
                    'current_demand': product['current_demand'],
                    'new_demand': product['new_demand'],
                    'demand_change_pct': product['demand_change_pct'],
                    'current_revenue': product['current_revenue'],
                    'new_revenue': product['new_revenue'],
                    'revenue_change_pct': product['revenue_change_pct'],
                    'current_profit': product['current_profit'],
                    'new_profit': product['new_profit'],
                    'profit_change_pct': product['profit_change_pct'],
                    'event_date': datetime.now(timezone.utc).date().isoformat(),
                    'created_at': datetime.now(timezone.utc).isoformat()
                }
                events_data.append(event_record)
        
        if events_data:
            self.clickhouse_client.insert('simulation_events', events_data)
            logger.info(f"Stored {len(events_data)} simulation events")
        
        # Store tornado results
        tornado_events = []
        for param in tornado_results['sensitivity_analysis']:
            for variation in param['variations']:
                tornado_event = {
                    'organization_id': organization_id,
                    'simulation_id': simulation_id,
                    'parameter': param['parameter'],
                    'variation': variation['variation'],
                    'value': variation['value'],
                    'total_profit': variation['total_profit'],
                    'low_impact': param['sensitivity']['low_impact'],
                    'high_impact': param['sensitivity']['high_impact'],
                    'impact_range': param['sensitivity']['range'],
                    'event_date': datetime.now(timezone.utc).date().isoformat(),
                    'created_at': datetime.now(timezone.utc).isoformat()
                }
                tornado_events.append(tornado_event)
        
        if tornado_events:
            self.clickhouse_client.insert('tornado_events', tornado_events)
            logger.info(f"Stored {len(tornado_events)} tornado events")
    
    async def _generate_simulation_plots(self, simulation_results: List[Dict], tornado_results: Dict, 
                                       organization_id: str, simulation_id: str):
        """Generate simulation plots"""
        logger.info("Generating simulation plots...")
        
        # What-if analysis plot
        await self._generate_what_if_plot(simulation_results, organization_id, simulation_id)
        
        # Tornado plot
        await self._generate_tornado_plot(tornado_results, organization_id, simulation_id)
    
    async def _generate_what_if_plot(self, simulation_results: List[Dict], organization_id: str, simulation_id: str):
        """Generate what-if analysis plot"""
        try:
            # Prepare data for plotting
            scenarios = []
            revenue_changes = []
            profit_changes = []
            
            for scenario in simulation_results:
                scenarios.append(scenario['scenario_name'])
                revenue_changes.append(scenario['summary']['avg_revenue_change_pct'])
                profit_changes.append(scenario['summary']['avg_profit_change_pct'])
            
            # Create plot
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
            
            # Revenue change plot
            bars1 = ax1.bar(scenarios, revenue_changes, color='skyblue', alpha=0.7)
            ax1.set_title('Average Revenue Change by Scenario')
            ax1.set_ylabel('Revenue Change (%)')
            ax1.tick_params(axis='x', rotation=45)
            
            # Add value labels on bars
            for bar, value in zip(bars1, revenue_changes):
                ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1,
                        f'{value:.1f}%', ha='center', va='bottom')
            
            # Profit change plot
            bars2 = ax2.bar(scenarios, profit_changes, color='lightgreen', alpha=0.7)
            ax2.set_title('Average Profit Change by Scenario')
            ax2.set_ylabel('Profit Change (%)')
            ax2.tick_params(axis='x', rotation=45)
            
            # Add value labels on bars
            for bar, value in zip(bars2, profit_changes):
                ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1,
                        f'{value:.1f}%', ha='center', va='bottom')
            
            plt.tight_layout()
            
            # Save plot
            plot_key = f"plots/{organization_id}/simulations/{simulation_id}/what_if_analysis.png"
            
            import io
            buf = io.BytesIO()
            plt.savefig(buf, format='png', dpi=300, bbox_inches='tight')
            buf.seek(0)
            
            await self.storage_client.upload_file(
                plot_key,
                buf.getvalue(),
                'image/png'
            )
            
            plt.close()
            logger.info(f"What-if analysis plot saved: {plot_key}")
            
        except Exception as e:
            logger.error(f"Failed to generate what-if plot: {e}")
    
    async def _generate_tornado_plot(self, tornado_results: Dict, organization_id: str, simulation_id: str):
        """Generate tornado sensitivity plot"""
        try:
            # Prepare data for plotting
            parameters = []
            low_impacts = []
            high_impacts = []
            
            for param in tornado_results['sensitivity_analysis']:
                parameters.append(param['parameter'])
                low_impacts.append(param['sensitivity']['low_impact'])
                high_impacts.append(param['sensitivity']['high_impact'])
            
            # Create tornado plot
            fig, ax = plt.subplots(figsize=(10, 8))
            
            y_pos = np.arange(len(parameters))
            
            # Plot bars
            ax.barh(y_pos, low_impacts, color='red', alpha=0.6, label='Low Variation')
            ax.barh(y_pos, high_impacts, color='green', alpha=0.6, label='High Variation')
            
            # Add zero line
            ax.axvline(x=0, color='black', linestyle='-', linewidth=0.5)
            
            # Customize plot
            ax.set_yticks(y_pos)
            ax.set_yticklabels(parameters)
            ax.set_xlabel('Profit Impact (%)')
            ax.set_title('Tornado Sensitivity Analysis')
            ax.legend()
            ax.grid(axis='x', alpha=0.3)
            
            # Add value labels
            for i, (low, high) in enumerate(zip(low_impacts, high_impacts)):
                ax.text(low, i, f'{low:.1f}%', ha='right', va='center', fontsize=8)
                ax.text(high, i, f'{high:.1f}%', ha='left', va='center', fontsize=8)
            
            plt.tight_layout()
            
            # Save plot
            plot_key = f"plots/{organization_id}/simulations/{simulation_id}/tornado_analysis.png"
            
            import io
            buf = io.BytesIO()
            plt.savefig(buf, format='png', dpi=300, bbox_inches='tight')
            buf.seek(0)
            
            await self.storage_client.upload_file(
                plot_key,
                buf.getvalue(),
                'image/png'
            )
            
            plt.close()
            logger.info(f"Tornado analysis plot saved: {plot_key}")
            
        except Exception as e:
            logger.error(f"Failed to generate tornado plot: {e}")
    
    async def listen_for_messages(self):
        """Listen for NATS messages"""
        logger.info("Starting to listen for simulation messages...")
        
        async def handle_simulation_request(msg):
            data = json.loads(msg.data.decode())
            await self.process_what_if_analysis(
                data['organization_id'],
                data['product_ids'],
                data['price_scenarios'],
                data.get('simulation_id')
            )
        
        # Subscribe to NATS subjects
        await self.nats_client.subscribe("sim.what_if", cb=handle_simulation_request)
        
        logger.info("Listening for simulation messages...")
        
        # Keep the worker running
        while True:
            await asyncio.sleep(1)

async def main():
    """Main entry point"""
    worker = SimulationWorker()
    await worker.initialize()
    await worker.listen_for_messages()

if __name__ == "__main__":
    asyncio.run(main())
