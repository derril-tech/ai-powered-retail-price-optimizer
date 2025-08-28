#!/usr/bin/env python3
"""
Feature Worker - Handles feature engineering for ML models
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Any
import pandas as pd
import numpy as np
from scipy import stats
import holidays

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

class FeatureWorker:
    """Handles feature engineering for ML models"""
    
    def __init__(self):
        self.config = get_config()
        self.postgres_pool = None
        self.clickhouse_client = None
        self.nats_client = None
        self.storage_client = None
        
    async def initialize(self):
        """Initialize database connections and messaging"""
        logger.info("Initializing Feature Worker...")
        
        # Initialize database connections
        self.postgres_pool = await get_postgres_pool()
        self.clickhouse_client = get_clickhouse_client()
        
        # Initialize messaging
        self.nats_client = await get_nats_client()
        
        # Initialize storage client
        self.storage_client = get_storage_client()
        
        logger.info("Feature Worker initialized successfully")
    
    async def process_feature_engineering(self, organization_id: str, product_ids: Optional[List[str]] = None):
        """Process feature engineering for products"""
        logger.info(f"Starting feature engineering for organization {organization_id}")
        
        try:
            # Get data from ClickHouse
            orders_df = await self._get_orders_data(organization_id, product_ids)
            prices_df = await self._get_prices_data(organization_id, product_ids)
            inventory_df = await self._get_inventory_data(organization_id, product_ids)
            competitors_df = await self._get_competitors_data(organization_id, product_ids)
            
            # Create features
            features_df = await self._create_features(
                orders_df, prices_df, inventory_df, competitors_df
            )
            
            # Store features in ClickHouse
            await self._store_features(features_df, organization_id)
            
            # Cache features for ML models
            await self._cache_features(features_df, organization_id)
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['FEATURES_COMPLETED'],
                {
                    "organization_id": organization_id,
                    "product_ids": product_ids,
                    "feature_count": len(features_df),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"Feature engineering completed for organization {organization_id}")
            
        except Exception as e:
            logger.error(f"Feature engineering failed: {str(e)}")
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['FEATURES_FAILED'],
                {
                    "organization_id": organization_id,
                    "product_ids": product_ids,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            raise
    
    async def _get_orders_data(self, organization_id: str, product_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Get orders data from ClickHouse"""
        logger.info("Fetching orders data...")
        
        # Build query
        query = f"""
            SELECT 
                product_id,
                variant_id,
                event_date,
                SUM(quantity) as daily_quantity,
                SUM(revenue) as daily_revenue,
                AVG(unit_price) as avg_unit_price,
                COUNT(DISTINCT order_id) as daily_orders,
                COUNT(*) as daily_line_items
            FROM order_events
            WHERE organization_id = '{organization_id}'
        """
        
        if product_ids:
            product_list = "', '".join(product_ids)
            query += f" AND product_id IN ('{product_list}')"
        
        query += """
            GROUP BY product_id, variant_id, event_date
            ORDER BY product_id, variant_id, event_date
        """
        
        # Execute query
        result = self.clickhouse_client.query(query)
        df = pd.DataFrame(result.result_rows, columns=result.column_names)
        
        # Convert data types
        df['event_date'] = pd.to_datetime(df['event_date'])
        df['daily_quantity'] = pd.to_numeric(df['daily_quantity'])
        df['daily_revenue'] = pd.to_numeric(df['daily_revenue'])
        df['avg_unit_price'] = pd.to_numeric(df['avg_unit_price'])
        df['daily_orders'] = pd.to_numeric(df['daily_orders'])
        df['daily_line_items'] = pd.to_numeric(df['daily_line_items'])
        
        logger.info(f"Retrieved {len(df)} order records")
        return df
    
    async def _get_prices_data(self, organization_id: str, product_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Get prices data from ClickHouse"""
        logger.info("Fetching prices data...")
        
        query = f"""
            SELECT 
                product_id,
                variant_id,
                event_date,
                new_price,
                old_price,
                price_changed
            FROM price_events
            WHERE organization_id = '{organization_id}'
        """
        
        if product_ids:
            product_list = "', '".join(product_ids)
            query += f" AND product_id IN ('{product_list}')"
        
        query += " ORDER BY product_id, variant_id, event_date"
        
        result = self.clickhouse_client.query(query)
        df = pd.DataFrame(result.result_rows, columns=result.column_names)
        
        # Convert data types
        df['event_date'] = pd.to_datetime(df['event_date'])
        df['new_price'] = pd.to_numeric(df['new_price'])
        df['old_price'] = pd.to_numeric(df['old_price'])
        df['price_changed'] = pd.to_numeric(df['price_changed'])
        
        logger.info(f"Retrieved {len(df)} price records")
        return df
    
    async def _get_inventory_data(self, organization_id: str, product_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Get inventory data from ClickHouse"""
        logger.info("Fetching inventory data...")
        
        query = f"""
            SELECT 
                variant_id,
                event_date,
                available
            FROM inventory_events
            WHERE organization_id = '{organization_id}'
        """
        
        if product_ids:
            # Join with product_events to filter by product_id
            product_list = "', '".join(product_ids)
            query = f"""
                SELECT 
                    i.variant_id,
                    i.event_date,
                    i.available
                FROM inventory_events i
                JOIN product_events p ON i.variant_id = p.variant_id
                WHERE i.organization_id = '{organization_id}'
                AND p.product_id IN ('{product_list}')
            """
        
        query += " ORDER BY variant_id, event_date"
        
        result = self.clickhouse_client.query(query)
        df = pd.DataFrame(result.result_rows, columns=result.column_names)
        
        # Convert data types
        df['event_date'] = pd.to_datetime(df['event_date'])
        df['available'] = pd.to_numeric(df['available'])
        
        logger.info(f"Retrieved {len(df)} inventory records")
        return df
    
    async def _get_competitors_data(self, organization_id: str, product_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Get competitors data from ClickHouse"""
        logger.info("Fetching competitors data...")
        
        query = f"""
            SELECT 
                product_id,
                event_date,
                AVG(competitor_price) as avg_competitor_price,
                MIN(competitor_price) as min_competitor_price,
                MAX(competitor_price) as max_competitor_price,
                COUNT(DISTINCT competitor_name) as competitor_count
            FROM competitor_events
            WHERE organization_id = '{organization_id}'
        """
        
        if product_ids:
            product_list = "', '".join(product_ids)
            query += f" AND product_id IN ('{product_list}')"
        
        query += """
            GROUP BY product_id, event_date
            ORDER BY product_id, event_date
        """
        
        result = self.clickhouse_client.query(query)
        df = pd.DataFrame(result.result_rows, columns=result.column_names)
        
        # Convert data types
        df['event_date'] = pd.to_datetime(df['event_date'])
        df['avg_competitor_price'] = pd.to_numeric(df['avg_competitor_price'])
        df['min_competitor_price'] = pd.to_numeric(df['min_competitor_price'])
        df['max_competitor_price'] = pd.to_numeric(df['max_competitor_price'])
        df['competitor_count'] = pd.to_numeric(df['competitor_count'])
        
        logger.info(f"Retrieved {len(df)} competitor records")
        return df
    
    async def _create_features(self, orders_df: pd.DataFrame, prices_df: pd.DataFrame, 
                              inventory_df: pd.DataFrame, competitors_df: pd.DataFrame) -> pd.DataFrame:
        """Create features from raw data"""
        logger.info("Creating features...")
        
        # Start with orders data as base
        features_df = orders_df.copy()
        
        # Add price features
        features_df = await self._add_price_features(features_df, prices_df)
        
        # Add inventory features
        features_df = await self._add_inventory_features(features_df, inventory_df)
        
        # Add competitor features
        features_df = await self._add_competitor_features(features_df, competitors_df)
        
        # Add time-based features
        features_df = await self._add_time_features(features_df)
        
        # Add lag/lead features
        features_df = await self._add_lag_lead_features(features_df)
        
        # Add seasonality features
        features_df = await self._add_seasonality_features(features_df)
        
        # Add promo flags
        features_df = await self._add_promo_features(features_df)
        
        # Add competitor index
        features_df = await self._add_competitor_index(features_df)
        
        # Add derived features
        features_df = await self._add_derived_features(features_df)
        
        logger.info(f"Created {len(features_df.columns)} features")
        return features_df
    
    async def _add_price_features(self, features_df: pd.DataFrame, prices_df: pd.DataFrame) -> pd.DataFrame:
        """Add price-related features"""
        logger.info("Adding price features...")
        
        # Merge price data
        features_df = features_df.merge(
            prices_df[['product_id', 'variant_id', 'event_date', 'new_price', 'old_price', 'price_changed']],
            on=['product_id', 'variant_id', 'event_date'],
            how='left'
        )
        
        # Fill missing prices with average unit price
        features_df['price'] = features_df['new_price'].fillna(features_df['avg_unit_price'])
        features_df['price_change'] = features_df['new_price'] - features_df['old_price']
        features_df['price_change_pct'] = (features_df['price_change'] / features_df['old_price']).fillna(0)
        
        # Price volatility (rolling standard deviation)
        features_df = features_df.sort_values(['product_id', 'variant_id', 'event_date'])
        features_df['price_volatility_7d'] = features_df.groupby(['product_id', 'variant_id'])['price'].rolling(7).std().reset_index(0, drop=True)
        features_df['price_volatility_30d'] = features_df.groupby(['product_id', 'variant_id'])['price'].rolling(30).std().reset_index(0, drop=True)
        
        return features_df
    
    async def _add_inventory_features(self, features_df: pd.DataFrame, inventory_df: pd.DataFrame) -> pd.DataFrame:
        """Add inventory-related features"""
        logger.info("Adding inventory features...")
        
        # Merge inventory data
        features_df = features_df.merge(
            inventory_df[['variant_id', 'event_date', 'available']],
            on=['variant_id', 'event_date'],
            how='left'
        )
        
        # Fill missing inventory with 0
        features_df['available'] = features_df['available'].fillna(0)
        
        # Inventory features
        features_df['inventory_ratio'] = features_df['available'] / (features_df['available'] + features_df['daily_quantity'])
        features_df['stockout_flag'] = (features_df['available'] == 0).astype(int)
        features_df['low_stock_flag'] = (features_df['available'] < features_df['daily_quantity']).astype(int)
        
        # Rolling inventory features
        features_df = features_df.sort_values(['product_id', 'variant_id', 'event_date'])
        features_df['avg_inventory_7d'] = features_df.groupby(['product_id', 'variant_id'])['available'].rolling(7).mean().reset_index(0, drop=True)
        features_df['avg_inventory_30d'] = features_df.groupby(['product_id', 'variant_id'])['available'].rolling(30).mean().reset_index(0, drop=True)
        
        return features_df
    
    async def _add_competitor_features(self, features_df: pd.DataFrame, competitors_df: pd.DataFrame) -> pd.DataFrame:
        """Add competitor-related features"""
        logger.info("Adding competitor features...")
        
        # Merge competitor data
        features_df = features_df.merge(
            competitors_df,
            on=['product_id', 'event_date'],
            how='left'
        )
        
        # Fill missing competitor data
        features_df['avg_competitor_price'] = features_df['avg_competitor_price'].fillna(features_df['price'])
        features_df['min_competitor_price'] = features_df['min_competitor_price'].fillna(features_df['price'])
        features_df['max_competitor_price'] = features_df['max_competitor_price'].fillna(features_df['price'])
        features_df['competitor_count'] = features_df['competitor_count'].fillna(0)
        
        # Competitor price features
        features_df['price_vs_avg_competitor'] = features_df['price'] - features_df['avg_competitor_price']
        features_df['price_vs_min_competitor'] = features_df['price'] - features_df['min_competitor_price']
        features_df['price_vs_max_competitor'] = features_df['price'] - features_df['max_competitor_price']
        features_df['price_competitiveness'] = (features_df['min_competitor_price'] - features_df['price']) / features_df['price']
        
        return features_df
    
    async def _add_time_features(self, features_df: pd.DataFrame) -> pd.DataFrame:
        """Add time-based features"""
        logger.info("Adding time features...")
        
        # Basic time features
        features_df['day_of_week'] = features_df['event_date'].dt.dayofweek
        features_df['day_of_month'] = features_df['event_date'].dt.day
        features_df['month'] = features_df['event_date'].dt.month
        features_df['quarter'] = features_df['event_date'].dt.quarter
        features_df['year'] = features_df['event_date'].dt.year
        features_df['is_weekend'] = features_df['day_of_week'].isin([5, 6]).astype(int)
        features_df['is_month_start'] = features_df['day_of_month'].isin([1, 2, 3]).astype(int)
        features_df['is_month_end'] = features_df['day_of_month'].isin([28, 29, 30, 31]).astype(int)
        
        # Holiday features (US holidays)
        us_holidays = holidays.US()
        features_df['is_holiday'] = features_df['event_date'].apply(lambda x: x in us_holidays).astype(int)
        
        # Days since epoch (for trend features)
        features_df['days_since_epoch'] = (features_df['event_date'] - pd.Timestamp('1970-01-01')).dt.days
        
        return features_df
    
    async def _add_lag_lead_features(self, features_df: pd.DataFrame) -> pd.DataFrame:
        """Add lag and lead features"""
        logger.info("Adding lag/lead features...")
        
        # Sort by product, variant, and date
        features_df = features_df.sort_values(['product_id', 'variant_id', 'event_date'])
        
        # Lag features (past values)
        for lag in [1, 3, 7, 14, 30]:
            features_df[f'quantity_lag_{lag}d'] = features_df.groupby(['product_id', 'variant_id'])['daily_quantity'].shift(lag)
            features_df[f'revenue_lag_{lag}d'] = features_df.groupby(['product_id', 'variant_id'])['daily_revenue'].shift(lag)
            features_df[f'price_lag_{lag}d'] = features_df.groupby(['product_id', 'variant_id'])['price'].shift(lag)
            features_df[f'orders_lag_{lag}d'] = features_df.groupby(['product_id', 'variant_id'])['daily_orders'].shift(lag)
        
        # Lead features (future values) - for training data
        for lead in [1, 3, 7]:
            features_df[f'quantity_lead_{lead}d'] = features_df.groupby(['product_id', 'variant_id'])['daily_quantity'].shift(-lead)
            features_df[f'revenue_lead_{lead}d'] = features_df.groupby(['product_id', 'variant_id'])['daily_revenue'].shift(-lead)
        
        # Rolling averages
        for window in [3, 7, 14, 30]:
            features_df[f'quantity_avg_{window}d'] = features_df.groupby(['product_id', 'variant_id'])['daily_quantity'].rolling(window).mean().reset_index(0, drop=True)
            features_df[f'revenue_avg_{window}d'] = features_df.groupby(['product_id', 'variant_id'])['daily_revenue'].rolling(window).mean().reset_index(0, drop=True)
            features_df[f'price_avg_{window}d'] = features_df.groupby(['product_id', 'variant_id'])['price'].rolling(window).mean().reset_index(0, drop=True)
        
        return features_df
    
    async def _add_seasonality_features(self, features_df: pd.DataFrame) -> pd.DataFrame:
        """Add seasonality features"""
        logger.info("Adding seasonality features...")
        
        # Cyclical encoding for day of week
        features_df['day_of_week_sin'] = np.sin(2 * np.pi * features_df['day_of_week'] / 7)
        features_df['day_of_week_cos'] = np.cos(2 * np.pi * features_df['day_of_week'] / 7)
        
        # Cyclical encoding for month
        features_df['month_sin'] = np.sin(2 * np.pi * features_df['month'] / 12)
        features_df['month_cos'] = np.cos(2 * np.pi * features_df['month'] / 12)
        
        # Cyclical encoding for day of month
        features_df['day_of_month_sin'] = np.sin(2 * np.pi * features_df['day_of_month'] / 31)
        features_df['day_of_month_cos'] = np.cos(2 * np.pi * features_df['day_of_month'] / 31)
        
        # Quarter encoding
        features_df['quarter_sin'] = np.sin(2 * np.pi * features_df['quarter'] / 4)
        features_df['quarter_cos'] = np.cos(2 * np.pi * features_df['quarter'] / 4)
        
        return features_df
    
    async def _add_promo_features(self, features_df: pd.DataFrame) -> pd.DataFrame:
        """Add promotional features"""
        logger.info("Adding promo features...")
        
        # Price promotion flags
        features_df['is_price_promotion'] = (features_df['price_change_pct'] < -0.05).astype(int)
        features_df['is_major_price_promotion'] = (features_df['price_change_pct'] < -0.15).astype(int)
        
        # Inventory-based promotion (clearance)
        features_df['is_clearance'] = ((features_df['inventory_ratio'] > 0.8) & (features_df['price_change_pct'] < -0.1)).astype(int)
        
        # Competitor-based promotion
        features_df['is_competitive_promotion'] = ((features_df['price_competitiveness'] > 0.1) & (features_df['price_change_pct'] < -0.05)).astype(int)
        
        # Rolling promotion features
        features_df = features_df.sort_values(['product_id', 'variant_id', 'event_date'])
        features_df['promo_days_7d'] = features_df.groupby(['product_id', 'variant_id'])['is_price_promotion'].rolling(7).sum().reset_index(0, drop=True)
        features_df['promo_days_30d'] = features_df.groupby(['product_id', 'variant_id'])['is_price_promotion'].rolling(30).sum().reset_index(0, drop=True)
        
        return features_df
    
    async def _add_competitor_index(self, features_df: pd.DataFrame) -> pd.DataFrame:
        """Add competitor index features"""
        logger.info("Adding competitor index features...")
        
        # Price position index (0 = lowest, 1 = highest)
        features_df['price_position_index'] = (features_df['price'] - features_df['min_competitor_price']) / (features_df['max_competitor_price'] - features_df['min_competitor_price'])
        features_df['price_position_index'] = features_df['price_position_index'].fillna(0.5)
        
        # Competitor price spread
        features_df['competitor_price_spread'] = features_df['max_competitor_price'] - features_df['min_competitor_price']
        features_df['competitor_price_spread_pct'] = features_df['competitor_price_spread'] / features_df['avg_competitor_price']
        
        # Market share proxy (based on price competitiveness)
        features_df['market_share_proxy'] = 1 / (1 + np.exp(features_df['price_competitiveness']))
        
        return features_df
    
    async def _add_derived_features(self, features_df: pd.DataFrame) -> pd.DataFrame:
        """Add derived features"""
        logger.info("Adding derived features...")
        
        # Revenue per order
        features_df['revenue_per_order'] = features_df['daily_revenue'] / features_df['daily_orders']
        features_df['revenue_per_order'] = features_df['revenue_per_order'].fillna(0)
        
        # Quantity per order
        features_df['quantity_per_order'] = features_df['daily_quantity'] / features_df['daily_orders']
        features_df['quantity_per_order'] = features_df['quantity_per_order'].fillna(0)
        
        # Price elasticity proxy (using lagged price and quantity)
        features_df['price_elasticity_proxy'] = (
            (features_df['daily_quantity'] - features_df['quantity_lag_7d']) / features_df['quantity_lag_7d']
        ) / (
            (features_df['price'] - features_df['price_lag_7d']) / features_df['price_lag_7d']
        )
        features_df['price_elasticity_proxy'] = features_df['price_elasticity_proxy'].fillna(0)
        
        # Demand volatility
        features_df['demand_volatility_7d'] = features_df.groupby(['product_id', 'variant_id'])['daily_quantity'].rolling(7).std().reset_index(0, drop=True)
        features_df['demand_volatility_30d'] = features_df.groupby(['product_id', 'variant_id'])['daily_quantity'].rolling(30).std().reset_index(0, drop=True)
        
        # Fill NaN values
        features_df = features_df.fillna(0)
        
        return features_df
    
    async def _store_features(self, features_df: pd.DataFrame, organization_id: str):
        """Store features in ClickHouse"""
        logger.info("Storing features in ClickHouse...")
        
        # Prepare data for ClickHouse
        features_data = []
        for _, row in features_df.iterrows():
            feature_record = {
                'organization_id': organization_id,
                'product_id': row['product_id'],
                'variant_id': row['variant_id'],
                'event_date': row['event_date'].strftime('%Y-%m-%d'),
                'features': json.dumps(row.to_dict()),
                'created_at': datetime.now(timezone.utc).isoformat()
            }
            features_data.append(feature_record)
        
        # Insert into ClickHouse
        if features_data:
            self.clickhouse_client.insert('features', features_data)
            logger.info(f"Stored {len(features_data)} feature records")
    
    async def _cache_features(self, features_df: pd.DataFrame, organization_id: str):
        """Cache features for ML models"""
        logger.info("Caching features for ML models...")
        
        # Group by product and variant
        for (product_id, variant_id), group in features_df.groupby(['product_id', 'variant_id']):
            # Convert to JSON
            features_json = group.to_json(orient='records', date_format='iso')
            
            # Store in S3
            cache_key = f"features/{organization_id}/{product_id}/{variant_id}/latest.json"
            await self.storage_client.upload_file(
                cache_key,
                features_json.encode(),
                'application/json'
            )
        
        logger.info(f"Cached features for {len(features_df.groupby(['product_id', 'variant_id']))} product variants")
    
    async def listen_for_messages(self):
        """Listen for NATS messages"""
        logger.info("Starting to listen for feature engineering messages...")
        
        async def handle_feature_request(msg):
            data = json.loads(msg.data.decode())
            await self.process_feature_engineering(
                data['organization_id'],
                data.get('product_ids')
            )
        
        # Subscribe to NATS subjects
        await self.nats_client.subscribe(EVENT_SUBJECTS['FEATURES_MAKE'], cb=handle_feature_request)
        
        logger.info("Listening for feature engineering messages...")
        
        # Keep the worker running
        while True:
            await asyncio.sleep(1)

async def main():
    """Main entry point"""
    worker = FeatureWorker()
    await worker.initialize()
    await worker.listen_for_messages()

if __name__ == "__main__":
    asyncio.run(main())
