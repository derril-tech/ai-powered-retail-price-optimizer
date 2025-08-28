#!/usr/bin/env python3
"""
Analytics Worker - Handles ClickHouse rollups and KPI jobs
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Any, Tuple
import pandas as pd
import numpy as np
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

class AnalyticsWorker:
    """Handles analytics rollups and KPI calculations"""
    
    def __init__(self):
        self.config = get_config()
        self.postgres_pool = None
        self.clickhouse_client = None
        self.nats_client = None
        self.storage_client = None
        
    async def initialize(self):
        """Initialize database connections and messaging"""
        logger.info("Initializing Analytics Worker...")
        
        # Initialize database connections
        self.postgres_pool = await get_postgres_pool()
        self.clickhouse_client = get_clickhouse_client()
        
        # Initialize messaging
        self.nats_client = await get_nats_client()
        
        # Initialize storage client
        self.storage_client = get_storage_client()
        
        logger.info("Analytics Worker initialized successfully")
    
    async def process_analytics_request(self, organization_id: str, analytics_type: str, 
                                      config: Dict, job_id: Optional[str] = None):
        """Process analytics request"""
        logger.info(f"Starting analytics job for organization {organization_id}")
        
        if not job_id:
            job_id = str(uuid.uuid4())
        
        try:
            # Process analytics based on type
            if analytics_type == "daily_rollup":
                await self._process_daily_rollup(organization_id, config, job_id)
            elif analytics_type == "kpi_calculation":
                await self._process_kpi_calculation(organization_id, config, job_id)
            elif analytics_type == "cohort_analysis":
                await self._process_cohort_analysis(organization_id, config, job_id)
            elif analytics_type == "seasonality_analysis":
                await self._process_seasonality_analysis(organization_id, config, job_id)
            else:
                raise ValueError(f"Unknown analytics type: {analytics_type}")
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                "analytics.completed",
                {
                    "organization_id": organization_id,
                    "job_id": job_id,
                    "analytics_type": analytics_type,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"Analytics job completed for organization {organization_id}")
            
        except Exception as e:
            logger.error(f"Analytics job failed: {str(e)}")
            await publish_event(
                self.nats_client,
                "analytics.failed",
                {
                    "organization_id": organization_id,
                    "job_id": job_id,
                    "analytics_type": analytics_type,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            raise
    
    async def _process_daily_rollup(self, organization_id: str, config: Dict, job_id: str):
        """Process daily data rollup"""
        logger.info("Processing daily rollup...")
        
        # Get date range
        end_date = datetime.now(timezone.utc).date()
        start_date = end_date - timedelta(days=config.get('days_back', 1))
        
        # Process orders rollup
        await self._rollup_orders(organization_id, start_date, end_date)
        
        # Process recommendations rollup
        await self._rollup_recommendations(organization_id, start_date, end_date)
        
        # Process publishes rollup
        await self._rollup_publishes(organization_id, start_date, end_date)
        
        # Process experiments rollup
        await self._rollup_experiments(organization_id, start_date, end_date)
        
        logger.info(f"Daily rollup completed for {start_date} to {end_date}")
    
    async def _rollup_orders(self, organization_id: str, start_date: datetime.date, end_date: datetime.date):
        """Rollup order data"""
        logger.info("Rolling up order data...")
        
        # Get order data from Postgres
        query = f"""
            SELECT 
                DATE(created_at) as order_date,
                count(*) as order_count,
                sum(total_price) as total_revenue,
                avg(total_price) as avg_order_value,
                count(DISTINCT customer_id) as unique_customers
            FROM catalog.orders
            WHERE organization_id = '{organization_id}'
                AND DATE(created_at) >= '{start_date}'
                AND DATE(created_at) <= '{end_date}'
            GROUP BY DATE(created_at)
            ORDER BY order_date
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        # Insert into ClickHouse
        if result:
            rollup_data = []
            for row in result:
                rollup_data.append({
                    'organization_id': organization_id,
                    'date': row['order_date'].isoformat(),
                    'metric_type': 'orders',
                    'order_count': row['order_count'],
                    'total_revenue': float(row['total_revenue']),
                    'avg_order_value': float(row['avg_order_value']),
                    'unique_customers': row['unique_customers'],
                    'created_at': datetime.now(timezone.utc).isoformat()
                })
            
            self.clickhouse_client.insert('daily_metrics', rollup_data)
            logger.info(f"Inserted {len(rollup_data)} order rollup records")
    
    async def _rollup_recommendations(self, organization_id: str, start_date: datetime.date, end_date: datetime.date):
        """Rollup recommendation data"""
        logger.info("Rolling up recommendation data...")
        
        query = f"""
            SELECT 
                DATE(created_at) as rec_date,
                count(*) as total_recommendations,
                count(CASE WHEN status = 'approved' THEN 1 END) as approved_recommendations,
                count(CASE WHEN status = 'rejected' THEN 1 END) as rejected_recommendations,
                avg(projected_profit - current_profit) as avg_profit_improvement,
                avg(confidence) as avg_confidence
            FROM optimization.recommendations
            WHERE organization_id = '{organization_id}'
                AND DATE(created_at) >= '{start_date}'
                AND DATE(created_at) <= '{end_date}'
            GROUP BY DATE(created_at)
            ORDER BY rec_date
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        # Insert into ClickHouse
        if result:
            rollup_data = []
            for row in result:
                rollup_data.append({
                    'organization_id': organization_id,
                    'date': row['rec_date'].isoformat(),
                    'metric_type': 'recommendations',
                    'total_recommendations': row['total_recommendations'],
                    'approved_recommendations': row['approved_recommendations'],
                    'rejected_recommendations': row['rejected_recommendations'],
                    'avg_profit_improvement': float(row['avg_profit_improvement'] or 0),
                    'avg_confidence': float(row['avg_confidence'] or 0),
                    'created_at': datetime.now(timezone.utc).isoformat()
                })
            
            self.clickhouse_client.insert('daily_metrics', rollup_data)
            logger.info(f"Inserted {len(rollup_data)} recommendation rollup records")
    
    async def _rollup_publishes(self, organization_id: str, start_date: datetime.date, end_date: datetime.date):
        """Rollup publish data"""
        logger.info("Rolling up publish data...")
        
        query = f"""
            SELECT 
                DATE(created_at) as publish_date,
                count(*) as total_publishes,
                count(CASE WHEN status = 'published' THEN 1 END) as successful_publishes,
                count(CASE WHEN status = 'failed' THEN 1 END) as failed_publishes,
                avg(new_price - old_price) as avg_price_change,
                sum(new_price - old_price) as total_price_impact
            FROM workflow.publishes
            WHERE organization_id = '{organization_id}'
                AND DATE(created_at) >= '{start_date}'
                AND DATE(created_at) <= '{end_date}'
            GROUP BY DATE(created_at)
            ORDER BY publish_date
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        # Insert into ClickHouse
        if result:
            rollup_data = []
            for row in result:
                rollup_data.append({
                    'organization_id': organization_id,
                    'date': row['publish_date'].isoformat(),
                    'metric_type': 'publishes',
                    'total_publishes': row['total_publishes'],
                    'successful_publishes': row['successful_publishes'],
                    'failed_publishes': row['failed_publishes'],
                    'avg_price_change': float(row['avg_price_change'] or 0),
                    'total_price_impact': float(row['total_price_impact'] or 0),
                    'created_at': datetime.now(timezone.utc).isoformat()
                })
            
            self.clickhouse_client.insert('daily_metrics', rollup_data)
            logger.info(f"Inserted {len(rollup_data)} publish rollup records")
    
    async def _rollup_experiments(self, organization_id: str, start_date: datetime.date, end_date: datetime.date):
        """Rollup experiment data"""
        logger.info("Rolling up experiment data...")
        
        query = f"""
            SELECT 
                DATE(created_at) as experiment_date,
                count(*) as total_experiments,
                count(CASE WHEN status = 'running' THEN 1 END) as active_experiments,
                count(CASE WHEN status = 'completed' THEN 1 END) as completed_experiments,
                avg(array_length(product_ids, 1)) as avg_products_per_experiment
            FROM experiments.experiments
            WHERE organization_id = '{organization_id}'
                AND DATE(created_at) >= '{start_date}'
                AND DATE(created_at) <= '{end_date}'
            GROUP BY DATE(created_at)
            ORDER BY experiment_date
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        # Insert into ClickHouse
        if result:
            rollup_data = []
            for row in result:
                rollup_data.append({
                    'organization_id': organization_id,
                    'date': row['experiment_date'].isoformat(),
                    'metric_type': 'experiments',
                    'total_experiments': row['total_experiments'],
                    'active_experiments': row['active_experiments'],
                    'completed_experiments': row['completed_experiments'],
                    'avg_products_per_experiment': float(row['avg_products_per_experiment'] or 0),
                    'created_at': datetime.now(timezone.utc).isoformat()
                })
            
            self.clickhouse_client.insert('daily_metrics', rollup_data)
            logger.info(f"Inserted {len(rollup_data)} experiment rollup records")
    
    async def _process_kpi_calculation(self, organization_id: str, config: Dict, job_id: str):
        """Process KPI calculations"""
        logger.info("Processing KPI calculations...")
        
        # Calculate date range
        end_date = datetime.now(timezone.utc)
        if config.get('period') == '7d':
            start_date = end_date - timedelta(days=7)
        elif config.get('period') == '30d':
            start_date = end_date - timedelta(days=30)
        elif config.get('period') == '90d':
            start_date = end_date - timedelta(days=90)
        else:
            start_date = end_date - timedelta(days=30)
        
        # Calculate KPIs
        kpis = await self._calculate_kpis(organization_id, start_date, end_date)
        
        # Store KPIs
        kpi_data = {
            'organization_id': organization_id,
            'job_id': job_id,
            'period': config.get('period', '30d'),
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat(),
            'kpis': kpis,
            'calculated_at': datetime.now(timezone.utc).isoformat()
        }
        
        # Store in ClickHouse
        self.clickhouse_client.insert('kpi_snapshots', [kpi_data])
        
        # Store JSON for easy access
        json_key = f"analytics/{organization_id}/kpis_{job_id}.json"
        await self.storage_client.upload_file(
            json_key,
            json.dumps(kpi_data, indent=2).encode(),
            'application/json'
        )
        
        logger.info(f"KPI calculation completed for period {config.get('period', '30d')}")
    
    async def _calculate_kpis(self, organization_id: str, start_date: datetime, end_date: datetime) -> Dict:
        """Calculate KPIs for the given period"""
        logger.info("Calculating KPIs...")
        
        # Revenue KPIs
        revenue_query = f"""
            SELECT 
                sum(total_price) as total_revenue,
                count(*) as total_orders,
                avg(total_price) as avg_order_value,
                count(DISTINCT customer_id) as unique_customers
            FROM catalog.orders
            WHERE organization_id = '{organization_id}'
                AND created_at >= '{start_date.isoformat()}'
                AND created_at <= '{end_date.isoformat()}'
        """
        
        async with self.postgres_pool.acquire() as conn:
            revenue_result = await conn.fetchrow(revenue_query)
        
        # Recommendation KPIs
        rec_query = f"""
            SELECT 
                count(*) as total_recommendations,
                count(CASE WHEN status = 'approved' THEN 1 END) as approved_recommendations,
                avg(projected_profit - current_profit) as avg_profit_improvement,
                avg(confidence) as avg_confidence
            FROM optimization.recommendations
            WHERE organization_id = '{organization_id}'
                AND created_at >= '{start_date.isoformat()}'
                AND created_at <= '{end_date.isoformat()}'
        """
        
        async with self.postgres_pool.acquire() as conn:
            rec_result = await conn.fetchrow(rec_query)
        
        # Publish KPIs
        publish_query = f"""
            SELECT 
                count(*) as total_publishes,
                count(CASE WHEN status = 'published' THEN 1 END) as successful_publishes,
                avg(new_price - old_price) as avg_price_change
            FROM workflow.publishes
            WHERE organization_id = '{organization_id}'
                AND created_at >= '{start_date.isoformat()}'
                AND created_at <= '{end_date.isoformat()}'
        """
        
        async with self.postgres_pool.acquire() as conn:
            publish_result = await conn.fetchrow(publish_query)
        
        # Elasticity KPIs
        elasticity_query = f"""
            SELECT 
                avg(elasticity) as avg_elasticity,
                count(*) as total_products,
                count(CASE WHEN significance >= 0.95 THEN 1 END) as significant_models
            FROM modeling.elasticities
            WHERE organization_id = '{organization_id}'
        """
        
        async with self.postgres_pool.acquire() as conn:
            elasticity_result = await conn.fetchrow(elasticity_query)
        
        return {
            "revenue": {
                "total_revenue": float(revenue_result['total_revenue'] or 0),
                "total_orders": int(revenue_result['total_orders'] or 0),
                "avg_order_value": float(revenue_result['avg_order_value'] or 0),
                "unique_customers": int(revenue_result['unique_customers'] or 0)
            },
            "recommendations": {
                "total_recommendations": int(rec_result['total_recommendations'] or 0),
                "approved_recommendations": int(rec_result['approved_recommendations'] or 0),
                "approval_rate": float(rec_result['approved_recommendations'] or 0) / max(float(rec_result['total_recommendations'] or 1), 1),
                "avg_profit_improvement": float(rec_result['avg_profit_improvement'] or 0),
                "avg_confidence": float(rec_result['avg_confidence'] or 0)
            },
            "publishes": {
                "total_publishes": int(publish_result['total_publishes'] or 0),
                "successful_publishes": int(publish_result['successful_publishes'] or 0),
                "success_rate": float(publish_result['successful_publishes'] or 0) / max(float(publish_result['total_publishes'] or 1), 1),
                "avg_price_change": float(publish_result['avg_price_change'] or 0)
            },
            "elasticities": {
                "avg_elasticity": float(elasticity_result['avg_elasticity'] or 0),
                "total_products": int(elasticity_result['total_products'] or 0),
                "significant_models": int(elasticity_result['significant_models'] or 0),
                "model_coverage": float(elasticity_result['significant_models'] or 0) / max(float(elasticity_result['total_products'] or 1), 1)
            }
        }
    
    async def _process_cohort_analysis(self, organization_id: str, config: Dict, job_id: str):
        """Process cohort analysis"""
        logger.info("Processing cohort analysis...")
        
        # Get cohort data
        cohort_data = await self._calculate_cohorts(organization_id, config)
        
        # Store results
        cohort_result = {
            'organization_id': organization_id,
            'job_id': job_id,
            'cohort_data': cohort_data,
            'calculated_at': datetime.now(timezone.utc).isoformat()
        }
        
        # Store in ClickHouse
        self.clickhouse_client.insert('cohort_analysis', [cohort_result])
        
        # Store JSON
        json_key = f"analytics/{organization_id}/cohorts_{job_id}.json"
        await self.storage_client.upload_file(
            json_key,
            json.dumps(cohort_result, indent=2).encode(),
            'application/json'
        )
        
        logger.info("Cohort analysis completed")
    
    async def _calculate_cohorts(self, organization_id: str, config: Dict) -> Dict:
        """Calculate cohort analysis"""
        # Get customer first purchase dates
        first_purchase_query = f"""
            SELECT 
                customer_id,
                min(created_at) as first_purchase_date
            FROM catalog.orders
            WHERE organization_id = '{organization_id}'
                AND customer_id IS NOT NULL
            GROUP BY customer_id
        """
        
        async with self.postgres_pool.acquire() as conn:
            first_purchases = await conn.fetch(first_purchase_query)
        
        # Get all purchases
        all_purchases_query = f"""
            SELECT 
                customer_id,
                created_at as purchase_date,
                total_price
            FROM catalog.orders
            WHERE organization_id = '{organization_id}'
                AND customer_id IS NOT NULL
            ORDER BY customer_id, created_at
        """
        
        async with self.postgres_pool.acquire() as conn:
            all_purchases = await conn.fetch(all_purchases_query)
        
        # Process cohort data
        cohorts = {}
        for fp in first_purchases:
            customer_id = fp['customer_id']
            first_date = fp['first_purchase_date'].date()
            cohort_month = first_date.replace(day=1)
            
            if cohort_month not in cohorts:
                cohorts[cohort_month] = {
                    'customers': set(),
                    'purchases': []
                }
            
            cohorts[cohort_month]['customers'].add(customer_id)
            
            # Add all purchases for this customer
            for purchase in all_purchases:
                if purchase['customer_id'] == customer_id:
                    cohorts[cohort_month]['purchases'].append({
                        'customer_id': customer_id,
                        'purchase_date': purchase['purchase_date'].date(),
                        'amount': float(purchase['total_price']),
                        'months_since_first': (purchase['purchase_date'].date() - first_date).days // 30
                    })
        
        # Calculate retention and revenue metrics
        cohort_metrics = {}
        for cohort_month, data in cohorts.items():
            total_customers = len(data['customers'])
            retention_by_month = {}
            revenue_by_month = {}
            
            for month in range(12):  # 12 months
                customers_in_month = set()
                revenue_in_month = 0
                
                for purchase in data['purchases']:
                    if purchase['months_since_first'] == month:
                        customers_in_month.add(purchase['customer_id'])
                        revenue_in_month += purchase['amount']
                
                retention_by_month[month] = len(customers_in_month) / total_customers if total_customers > 0 else 0
                revenue_by_month[month] = revenue_in_month
            
            cohort_metrics[cohort_month.isoformat()] = {
                'total_customers': total_customers,
                'retention_by_month': retention_by_month,
                'revenue_by_month': revenue_by_month
            }
        
        return cohort_metrics
    
    async def _process_seasonality_analysis(self, organization_id: str, config: Dict, job_id: str):
        """Process seasonality analysis"""
        logger.info("Processing seasonality analysis...")
        
        # Get historical data
        seasonality_data = await self._calculate_seasonality(organization_id, config)
        
        # Store results
        seasonality_result = {
            'organization_id': organization_id,
            'job_id': job_id,
            'seasonality_data': seasonality_data,
            'calculated_at': datetime.now(timezone.utc).isoformat()
        }
        
        # Store in ClickHouse
        self.clickhouse_client.insert('seasonality_analysis', [seasonality_result])
        
        # Store JSON
        json_key = f"analytics/{organization_id}/seasonality_{job_id}.json"
        await self.storage_client.upload_file(
            json_key,
            json.dumps(seasonality_result, indent=2).encode(),
            'application/json'
        )
        
        logger.info("Seasonality analysis completed")
    
    async def _calculate_seasonality(self, organization_id: str, config: Dict) -> Dict:
        """Calculate seasonality patterns"""
        # Get historical order data
        query = f"""
            SELECT 
                DATE(created_at) as order_date,
                EXTRACT(DOW FROM created_at) as day_of_week,
                EXTRACT(MONTH FROM created_at) as month,
                EXTRACT(WEEK FROM created_at) as week_of_year,
                count(*) as order_count,
                sum(total_price) as total_revenue
            FROM catalog.orders
            WHERE organization_id = '{organization_id}'
                AND created_at >= NOW() - INTERVAL '1 year'
            GROUP BY DATE(created_at), EXTRACT(DOW FROM created_at), 
                     EXTRACT(MONTH FROM created_at), EXTRACT(WEEK FROM created_at)
            ORDER BY order_date
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query)
        
        # Process seasonality data
        daily_patterns = {}
        monthly_patterns = {}
        weekly_patterns = {}
        
        for row in result:
            # Daily patterns
            dow = int(row['day_of_week'])
            if dow not in daily_patterns:
                daily_patterns[dow] = {'orders': [], 'revenue': []}
            daily_patterns[dow]['orders'].append(row['order_count'])
            daily_patterns[dow]['revenue'].append(float(row['total_revenue']))
            
            # Monthly patterns
            month = int(row['month'])
            if month not in monthly_patterns:
                monthly_patterns[month] = {'orders': [], 'revenue': []}
            monthly_patterns[month]['orders'].append(row['order_count'])
            monthly_patterns[month]['revenue'].append(float(row['total_revenue']))
            
            # Weekly patterns
            week = int(row['week_of_year'])
            if week not in weekly_patterns:
                weekly_patterns[week] = {'orders': [], 'revenue': []}
            weekly_patterns[week]['orders'].append(row['order_count'])
            weekly_patterns[week]['revenue'].append(float(row['total_revenue']))
        
        # Calculate averages
        def calculate_averages(patterns):
            averages = {}
            for key, data in patterns.items():
                averages[key] = {
                    'avg_orders': np.mean(data['orders']) if data['orders'] else 0,
                    'avg_revenue': np.mean(data['revenue']) if data['revenue'] else 0,
                    'std_orders': np.std(data['orders']) if data['orders'] else 0,
                    'std_revenue': np.std(data['revenue']) if data['revenue'] else 0
                }
            return averages
        
        return {
            'daily_patterns': calculate_averages(daily_patterns),
            'monthly_patterns': calculate_averages(monthly_patterns),
            'weekly_patterns': calculate_averages(weekly_patterns)
        }
    
    async def listen_for_messages(self):
        """Listen for NATS messages"""
        logger.info("Starting to listen for analytics messages...")
        
        async def handle_analytics_request(msg):
            data = json.loads(msg.data.decode())
            await self.process_analytics_request(
                data['organization_id'],
                data['analytics_type'],
                data['config'],
                data.get('job_id')
            )
        
        # Subscribe to NATS subjects
        await self.nats_client.subscribe("analytics.process", cb=handle_analytics_request)
        
        logger.info("Listening for analytics messages...")
        
        # Keep the worker running
        while True:
            await asyncio.sleep(1)

async def main():
    """Main entry point"""
    worker = AnalyticsWorker()
    await worker.initialize()
    await worker.listen_for_messages()

if __name__ == "__main__":
    asyncio.run(main())
