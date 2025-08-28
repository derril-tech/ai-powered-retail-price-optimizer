#!/usr/bin/env python3
"""
Elasticity Worker - Handles price elasticity estimation using EconML Double ML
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
from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier
from sklearn.linear_model import LassoCV, LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
from sklearn.cluster import KMeans
import econml
from econml.dml import CausalForestDML, LinearDML
from econml.inference import BootstrapInference
import joblib

# Add the workers directory to the path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from shared.models import ElasticityData, DataValidationError
from shared.database import get_postgres_pool, get_clickhouse_client
from shared.messaging import get_nats_client, publish_event, EVENT_SUBJECTS
from shared.storage import get_storage_client
from shared.config import get_config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ElasticityWorker:
    """Handles price elasticity estimation using EconML"""
    
    def __init__(self):
        self.config = get_config()
        self.postgres_pool = None
        self.clickhouse_client = None
        self.nats_client = None
        self.storage_client = None
        
    async def initialize(self):
        """Initialize database connections and messaging"""
        logger.info("Initializing Elasticity Worker...")
        
        # Initialize database connections
        self.postgres_pool = await get_postgres_pool()
        self.clickhouse_client = get_clickhouse_client()
        
        # Initialize messaging
        self.nats_client = await get_nats_client()
        
        # Initialize storage client
        self.storage_client = get_storage_client()
        
        logger.info("Elasticity Worker initialized successfully")
    
    async def process_elasticity_estimation(self, organization_id: str, product_ids: Optional[List[str]] = None):
        """Process elasticity estimation for products"""
        logger.info(f"Starting elasticity estimation for organization {organization_id}")
        
        try:
            # Get features data
            features_df = await self._get_features_data(organization_id, product_ids)
            
            if features_df.empty:
                logger.warning("No features data available for elasticity estimation")
                return
            
            # Process each product variant
            elasticity_results = []
            for (product_id, variant_id), group in features_df.groupby(['product_id', 'variant_id']):
                try:
                    result = await self._estimate_elasticity(group, organization_id, product_id, variant_id)
                    if result:
                        elasticity_results.append(result)
                except Exception as e:
                    logger.error(f"Failed to estimate elasticity for {product_id}/{variant_id}: {e}")
                    continue
            
            # Store results in PostgreSQL
            await self._store_elasticity_results(elasticity_results)
            
            # Store results in ClickHouse
            await self._store_elasticity_events(elasticity_results)
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['ELASTICITY_COMPLETED'],
                {
                    "organization_id": organization_id,
                    "product_ids": product_ids,
                    "results_count": len(elasticity_results),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"Elasticity estimation completed for organization {organization_id}")
            
        except Exception as e:
            logger.error(f"Elasticity estimation failed: {str(e)}")
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['ELASTICITY_FAILED'],
                {
                    "organization_id": organization_id,
                    "product_ids": product_ids,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            raise
    
    async def _get_features_data(self, organization_id: str, product_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Get features data from ClickHouse"""
        logger.info("Fetching features data...")
        
        query = f"""
            SELECT 
                product_id,
                variant_id,
                event_date,
                features
            FROM features
            WHERE organization_id = '{organization_id}'
        """
        
        if product_ids:
            product_list = "', '".join(product_ids)
            query += f" AND product_id IN ('{product_list}')"
        
        query += " ORDER BY product_id, variant_id, event_date"
        
        result = self.clickhouse_client.query(query)
        
        if not result.result_rows:
            return pd.DataFrame()
        
        # Parse features JSON
        data = []
        for row in result.result_rows:
            features = json.loads(row[3])  # features column
            data.append({
                'product_id': row[0],
                'variant_id': row[1],
                'event_date': row[2],
                **features
            })
        
        df = pd.DataFrame(data)
        df['event_date'] = pd.to_datetime(df['event_date'])
        
        logger.info(f"Retrieved {len(df)} feature records")
        return df
    
    async def _estimate_elasticity(self, group_df: pd.DataFrame, organization_id: str, 
                                 product_id: str, variant_id: str) -> Optional[Dict]:
        """Estimate elasticity for a single product variant"""
        logger.info(f"Estimating elasticity for {product_id}/{variant_id}")
        
        # Prepare data
        X, T, Y = self._prepare_elasticity_data(group_df)
        
        if len(X) < self.config.min_sample_size:
            logger.warning(f"Insufficient data for {product_id}/{variant_id}: {len(X)} samples")
            return None
        
        # Try different estimation methods
        methods = [
            ('linear_dml', self._estimate_linear_dml),
            ('causal_forest', self._estimate_causal_forest),
            ('cluster_fallback', self._estimate_cluster_fallback)
        ]
        
        for method_name, method_func in methods:
            try:
                elasticity, confidence_interval, significance = await method_func(X, T, Y)
                
                if elasticity is not None:
                    logger.info(f"Successfully estimated elasticity using {method_name}: {elasticity:.4f}")
                    
                    return {
                        'organization_id': organization_id,
                        'product_id': product_id,
                        'variant_id': variant_id,
                        'elasticity': elasticity,
                        'confidence_lower': confidence_interval[0],
                        'confidence_upper': confidence_interval[1],
                        'significance': significance,
                        'sample_size': len(X),
                        'method': method_name,
                        'model_version': 'v1.0',
                        'created_at': datetime.now(timezone.utc),
                        'updated_at': datetime.now(timezone.utc)
                    }
                    
            except Exception as e:
                logger.warning(f"Method {method_name} failed for {product_id}/{variant_id}: {e}")
                continue
        
        logger.error(f"All elasticity estimation methods failed for {product_id}/{variant_id}")
        return None
    
    def _prepare_elasticity_data(self, df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Prepare data for elasticity estimation"""
        # Sort by date
        df = df.sort_values('event_date')
        
        # Define treatment (price) and outcome (quantity)
        T = df['price'].values  # Treatment: price
        Y = df['daily_quantity'].values  # Outcome: quantity
        
        # Define features (confounders)
        feature_columns = [
            # Time features
            'day_of_week_sin', 'day_of_week_cos', 'month_sin', 'month_cos',
            'day_of_month_sin', 'day_of_month_cos', 'quarter_sin', 'quarter_cos',
            'is_weekend', 'is_month_start', 'is_month_end', 'is_holiday',
            'days_since_epoch',
            
            # Lag features
            'quantity_lag_1d', 'quantity_lag_3d', 'quantity_lag_7d', 'quantity_lag_14d',
            'revenue_lag_1d', 'revenue_lag_3d', 'revenue_lag_7d', 'revenue_lag_14d',
            'orders_lag_1d', 'orders_lag_3d', 'orders_lag_7d', 'orders_lag_14d',
            
            # Rolling averages
            'quantity_avg_7d', 'quantity_avg_14d', 'quantity_avg_30d',
            'revenue_avg_7d', 'revenue_avg_14d', 'revenue_avg_30d',
            'price_avg_7d', 'price_avg_14d', 'price_avg_30d',
            
            # Inventory features
            'available', 'inventory_ratio', 'stockout_flag', 'low_stock_flag',
            'avg_inventory_7d', 'avg_inventory_30d',
            
            # Competitor features
            'avg_competitor_price', 'min_competitor_price', 'max_competitor_price',
            'competitor_count', 'price_vs_avg_competitor', 'price_vs_min_competitor',
            'price_vs_max_competitor', 'price_competitiveness',
            'price_position_index', 'competitor_price_spread', 'competitor_price_spread_pct',
            'market_share_proxy',
            
            # Promo features
            'is_price_promotion', 'is_major_price_promotion', 'is_clearance',
            'is_competitive_promotion', 'promo_days_7d', 'promo_days_30d',
            
            # Volatility features
            'price_volatility_7d', 'price_volatility_30d',
            'demand_volatility_7d', 'demand_volatility_30d',
            
            # Derived features
            'revenue_per_order', 'quantity_per_order', 'price_elasticity_proxy'
        ]
        
        # Filter available features
        available_features = [col for col in feature_columns if col in df.columns]
        
        if not available_features:
            # Fallback to basic features
            available_features = ['day_of_week', 'month', 'year', 'is_weekend']
            available_features = [col for col in available_features if col in df.columns]
        
        X = df[available_features].fillna(0).values
        
        # Standardize features
        scaler = StandardScaler()
        X = scaler.fit_transform(X)
        
        return X, T, Y
    
    async def _estimate_linear_dml(self, X: np.ndarray, T: np.ndarray, Y: np.ndarray) -> Tuple[float, Tuple[float, float], float]:
        """Estimate elasticity using Linear Double ML"""
        try:
            # Split data
            X_train, X_test, T_train, T_test, Y_train, Y_test = train_test_split(
                X, T, Y, test_size=0.3, random_state=42
            )
            
            # Initialize models
            model_t = LassoCV(cv=3, random_state=42)
            model_y = LassoCV(cv=3, random_state=42)
            
            # Initialize Linear DML
            est = LinearDML(
                model_y=model_y,
                model_t=model_t,
                random_state=42
            )
            
            # Fit the model
            est.fit(Y_train, T_train, X=X_train)
            
            # Get treatment effect (elasticity)
            effect = est.effect(X_test)
            elasticity = np.mean(effect)
            
            # Bootstrap confidence intervals
            inference = BootstrapInference(n_bootstrap_samples=1000, random_state=42)
            effect_inference = est.effect_inference(X_test, inference=inference)
            
            confidence_interval = (
                effect_inference.conf_int_mean()[0],
                effect_inference.conf_int_mean()[1]
            )
            
            # Calculate significance (p-value)
            significance = 1 - effect_inference.pvalue_mean()
            
            return elasticity, confidence_interval, significance
            
        except Exception as e:
            logger.error(f"Linear DML estimation failed: {e}")
            raise
    
    async def _estimate_causal_forest(self, X: np.ndarray, T: np.ndarray, Y: np.ndarray) -> Tuple[float, Tuple[float, float], float]:
        """Estimate elasticity using Causal Forest"""
        try:
            # Split data
            X_train, X_test, T_train, T_test, Y_train, Y_test = train_test_split(
                X, T, Y, test_size=0.3, random_state=42
            )
            
            # Initialize Causal Forest
            est = CausalForestDML(
                model_y=RandomForestRegressor(n_estimators=100, random_state=42),
                model_t=RandomForestRegressor(n_estimators=100, random_state=42),
                n_estimators=100,
                random_state=42
            )
            
            # Fit the model
            est.fit(Y_train, T_train, X=X_train)
            
            # Get treatment effect (elasticity)
            effect = est.effect(X_test)
            elasticity = np.mean(effect)
            
            # Bootstrap confidence intervals
            inference = BootstrapInference(n_bootstrap_samples=1000, random_state=42)
            effect_inference = est.effect_inference(X_test, inference=inference)
            
            confidence_interval = (
                effect_inference.conf_int_mean()[0],
                effect_inference.conf_int_mean()[1]
            )
            
            # Calculate significance (p-value)
            significance = 1 - effect_inference.pvalue_mean()
            
            return elasticity, confidence_interval, significance
            
        except Exception as e:
            logger.error(f"Causal Forest estimation failed: {e}")
            raise
    
    async def _estimate_cluster_fallback(self, X: np.ndarray, T: np.ndarray, Y: np.ndarray) -> Tuple[float, Tuple[float, float], float]:
        """Fallback elasticity estimation using clustering and regression"""
        try:
            # Cluster data to identify similar price points
            n_clusters = min(5, len(X) // 10)  # Adaptive number of clusters
            if n_clusters < 2:
                n_clusters = 2
            
            kmeans = KMeans(n_clusters=n_clusters, random_state=42)
            clusters = kmeans.fit_predict(X)
            
            # Calculate elasticity for each cluster
            cluster_elasticities = []
            cluster_weights = []
            
            for cluster_id in range(n_clusters):
                cluster_mask = clusters == cluster_id
                if np.sum(cluster_mask) < 10:  # Need minimum samples
                    continue
                
                T_cluster = T[cluster_mask]
                Y_cluster = Y[cluster_mask]
                
                # Simple linear regression for elasticity
                if len(np.unique(T_cluster)) > 1:
                    # Add intercept
                    T_cluster_with_intercept = np.column_stack([np.ones(len(T_cluster)), T_cluster])
                    
                    # OLS regression
                    beta = np.linalg.lstsq(T_cluster_with_intercept, Y_cluster, rcond=None)[0]
                    elasticity_cluster = beta[1] * np.mean(T_cluster) / np.mean(Y_cluster)
                    
                    cluster_elasticities.append(elasticity_cluster)
                    cluster_weights.append(np.sum(cluster_mask))
            
            if not cluster_elasticities:
                raise ValueError("No valid clusters found")
            
            # Weighted average of cluster elasticities
            weights = np.array(cluster_weights) / np.sum(cluster_weights)
            elasticity = np.average(cluster_elasticities, weights=weights)
            
            # Bootstrap confidence intervals
            bootstrap_elasticities = []
            for _ in range(1000):
                # Bootstrap sample
                indices = np.random.choice(len(cluster_elasticities), size=len(cluster_elasticities), replace=True)
                bootstrap_elasticity = np.average([cluster_elasticities[i] for i in indices], 
                                                weights=[weights[i] for i in indices])
                bootstrap_elasticities.append(bootstrap_elasticity)
            
            confidence_interval = (
                np.percentile(bootstrap_elasticities, 2.5),
                np.percentile(bootstrap_elasticities, 97.5)
            )
            
            # Calculate significance (based on confidence interval width)
            ci_width = confidence_interval[1] - confidence_interval[0]
            significance = max(0, 1 - ci_width / abs(elasticity)) if elasticity != 0 else 0
            
            return elasticity, confidence_interval, significance
            
        except Exception as e:
            logger.error(f"Cluster fallback estimation failed: {e}")
            raise
    
    async def _store_elasticity_results(self, elasticity_results: List[Dict]):
        """Store elasticity results in PostgreSQL"""
        logger.info("Storing elasticity results in PostgreSQL...")
        
        if not elasticity_results:
            return
        
        async with self.postgres_pool.acquire() as conn:
            for result in elasticity_results:
                await conn.execute("""
                    INSERT INTO modeling.elasticities (
                        organization_id, product_id, variant_id, elasticity,
                        confidence_lower, confidence_upper, significance,
                        sample_size, model_version, created_at, updated_at
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                    ON CONFLICT (organization_id, product_id, variant_id)
                    DO UPDATE SET
                        elasticity = EXCLUDED.elasticity,
                        confidence_lower = EXCLUDED.confidence_lower,
                        confidence_upper = EXCLUDED.confidence_upper,
                        significance = EXCLUDED.significance,
                        sample_size = EXCLUDED.sample_size,
                        model_version = EXCLUDED.model_version,
                        updated_at = EXCLUDED.updated_at
                """, *result.values())
        
        logger.info(f"Stored {len(elasticity_results)} elasticity results")
    
    async def _store_elasticity_events(self, elasticity_results: List[Dict]):
        """Store elasticity events in ClickHouse"""
        logger.info("Storing elasticity events in ClickHouse...")
        
        if not elasticity_results:
            return
        
        # Prepare data for ClickHouse
        events_data = []
        for result in elasticity_results:
            event_record = {
                'organization_id': result['organization_id'],
                'product_id': result['product_id'],
                'variant_id': result['variant_id'],
                'elasticity': result['elasticity'],
                'confidence_lower': result['confidence_lower'],
                'confidence_upper': result['confidence_upper'],
                'significance': result['significance'],
                'sample_size': result['sample_size'],
                'method': result['method'],
                'model_version': result['model_version'],
                'event_date': datetime.now(timezone.utc).date().isoformat(),
                'created_at': datetime.now(timezone.utc).isoformat()
            }
            events_data.append(event_record)
        
        # Insert into ClickHouse
        if events_data:
            self.clickhouse_client.insert('elasticity_events', events_data)
            logger.info(f"Stored {len(events_data)} elasticity events")
    
    async def listen_for_messages(self):
        """Listen for NATS messages"""
        logger.info("Starting to listen for elasticity estimation messages...")
        
        async def handle_elasticity_request(msg):
            data = json.loads(msg.data.decode())
            await self.process_elasticity_estimation(
                data['organization_id'],
                data.get('product_ids')
            )
        
        # Subscribe to NATS subjects
        await self.nats_client.subscribe(EVENT_SUBJECTS['MODEL_ELASTICITY'], cb=handle_elasticity_request)
        
        logger.info("Listening for elasticity estimation messages...")
        
        # Keep the worker running
        while True:
            await asyncio.sleep(1)

async def main():
    """Main entry point"""
    worker = ElasticityWorker()
    await worker.initialize()
    await worker.listen_for_messages()

if __name__ == "__main__":
    asyncio.run(main())
