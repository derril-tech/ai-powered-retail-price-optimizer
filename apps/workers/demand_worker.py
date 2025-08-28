#!/usr/bin/env python3
"""
Demand Worker - Handles demand forecasting using LightGBM/XGBoost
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
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
from sklearn.preprocessing import StandardScaler
import lightgbm as lgb
import xgboost as xgb
from sklearn.inspection import partial_dependence
import matplotlib.pyplot as plt
import seaborn as sns
import joblib

# Add the workers directory to the path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from shared.models import DemandModelData, DataValidationError
from shared.database import get_postgres_pool, get_clickhouse_client
from shared.messaging import get_nats_client, publish_event, EVENT_SUBJECTS
from shared.storage import get_storage_client
from shared.config import get_config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DemandWorker:
    """Handles demand forecasting using ML models"""
    
    def __init__(self):
        self.config = get_config()
        self.postgres_pool = None
        self.clickhouse_client = None
        self.nats_client = None
        self.storage_client = None
        
    async def initialize(self):
        """Initialize database connections and messaging"""
        logger.info("Initializing Demand Worker...")
        
        # Initialize database connections
        self.postgres_pool = await get_postgres_pool()
        self.clickhouse_client = get_clickhouse_client()
        
        # Initialize messaging
        self.nats_client = await get_nats_client()
        
        # Initialize storage client
        self.storage_client = get_storage_client()
        
        logger.info("Demand Worker initialized successfully")
    
    async def process_demand_forecasting(self, organization_id: str, product_ids: Optional[List[str]] = None):
        """Process demand forecasting for products"""
        logger.info(f"Starting demand forecasting for organization {organization_id}")
        
        try:
            # Get features data
            features_df = await self._get_features_data(organization_id, product_ids)
            
            if features_df.empty:
                logger.warning("No features data available for demand forecasting")
                return
            
            # Process each product variant
            demand_results = []
            for (product_id, variant_id), group in features_df.groupby(['product_id', 'variant_id']):
                try:
                    result = await self._forecast_demand(group, organization_id, product_id, variant_id)
                    if result:
                        demand_results.append(result)
                except Exception as e:
                    logger.error(f"Failed to forecast demand for {product_id}/{variant_id}: {e}")
                    continue
            
            # Store results in PostgreSQL
            await self._store_demand_results(demand_results)
            
            # Store results in ClickHouse
            await self._store_demand_events(demand_results)
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['DEMAND_COMPLETED'],
                {
                    "organization_id": organization_id,
                    "product_ids": product_ids,
                    "results_count": len(demand_results),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"Demand forecasting completed for organization {organization_id}")
            
        except Exception as e:
            logger.error(f"Demand forecasting failed: {str(e)}")
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['DEMAND_FAILED'],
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
    
    async def _forecast_demand(self, group_df: pd.DataFrame, organization_id: str, 
                             product_id: str, variant_id: str) -> Optional[Dict]:
        """Forecast demand for a single product variant"""
        logger.info(f"Forecasting demand for {product_id}/{variant_id}")
        
        # Prepare data
        X, y = self._prepare_demand_data(group_df)
        
        if len(X) < self.config.min_sample_size:
            logger.warning(f"Insufficient data for {product_id}/{variant_id}: {len(X)} samples")
            return None
        
        # Try different models
        models = [
            ('lightgbm', self._train_lightgbm_model),
            ('xgboost', self._train_xgboost_model)
        ]
        
        best_result = None
        best_score = float('-inf')
        
        for model_name, model_func in models:
            try:
                result = await model_func(X, y, organization_id, product_id, variant_id)
                
                if result and result['metrics']['r2_score'] > best_score:
                    best_result = result
                    best_score = result['metrics']['r2_score']
                    
            except Exception as e:
                logger.warning(f"Model {model_name} failed for {product_id}/{variant_id}: {e}")
                continue
        
        if best_result:
            logger.info(f"Successfully forecasted demand using {best_result['model_type']}: R² = {best_score:.4f}")
            return best_result
        
        logger.error(f"All demand forecasting models failed for {product_id}/{variant_id}")
        return None
    
    def _prepare_demand_data(self, df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        """Prepare data for demand forecasting"""
        # Sort by date
        df = df.sort_values('event_date')
        
        # Define target (future demand)
        y = df['daily_quantity'].values
        
        # Define features
        feature_columns = [
            # Time features
            'day_of_week_sin', 'day_of_week_cos', 'month_sin', 'month_cos',
            'day_of_month_sin', 'day_of_month_cos', 'quarter_sin', 'quarter_cos',
            'is_weekend', 'is_month_start', 'is_month_end', 'is_holiday',
            'days_since_epoch',
            
            # Price features
            'price', 'price_change', 'price_change_pct', 'price_volatility_7d', 'price_volatility_30d',
            'price_avg_7d', 'price_avg_14d', 'price_avg_30d',
            
            # Lag features
            'quantity_lag_1d', 'quantity_lag_3d', 'quantity_lag_7d', 'quantity_lag_14d', 'quantity_lag_30d',
            'revenue_lag_1d', 'revenue_lag_3d', 'revenue_lag_7d', 'revenue_lag_14d', 'revenue_lag_30d',
            'orders_lag_1d', 'orders_lag_3d', 'orders_lag_7d', 'orders_lag_14d', 'orders_lag_30d',
            
            # Rolling averages
            'quantity_avg_7d', 'quantity_avg_14d', 'quantity_avg_30d',
            'revenue_avg_7d', 'revenue_avg_14d', 'revenue_avg_30d',
            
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
            'demand_volatility_7d', 'demand_volatility_30d',
            
            # Derived features
            'revenue_per_order', 'quantity_per_order', 'price_elasticity_proxy'
        ]
        
        # Filter available features
        available_features = [col for col in feature_columns if col in df.columns]
        
        if not available_features:
            # Fallback to basic features
            available_features = ['day_of_week', 'month', 'year', 'is_weekend', 'price']
            available_features = [col for col in available_features if col in df.columns]
        
        X = df[available_features].fillna(0).values
        
        # Standardize features
        scaler = StandardScaler()
        X = scaler.fit_transform(X)
        
        return X, y
    
    async def _train_lightgbm_model(self, X: np.ndarray, y: np.ndarray, 
                                  organization_id: str, product_id: str, variant_id: str) -> Optional[Dict]:
        """Train LightGBM model for demand forecasting"""
        try:
            # Split data
            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=0.2, random_state=42
            )
            
            # LightGBM parameters
            params = {
                'objective': 'regression',
                'metric': 'rmse',
                'boosting_type': 'gbdt',
                'num_leaves': 31,
                'learning_rate': 0.05,
                'feature_fraction': 0.9,
                'bagging_fraction': 0.8,
                'bagging_freq': 5,
                'verbose': -1,
                'random_state': 42
            }
            
            # Create datasets
            train_data = lgb.Dataset(X_train, label=y_train)
            valid_data = lgb.Dataset(X_test, label=y_test, reference=train_data)
            
            # Train model
            model = lgb.train(
                params,
                train_data,
                valid_sets=[valid_data],
                num_boost_round=1000,
                callbacks=[lgb.early_stopping(stopping_rounds=50)]
            )
            
            # Make predictions
            y_pred = model.predict(X_test)
            
            # Calculate metrics
            metrics = self._calculate_metrics(y_test, y_pred)
            
            # Generate PDP/ICE plots
            pdp_data = await self._generate_pdp_plots(model, X_test, organization_id, product_id, variant_id, 'lightgbm')
            
            # Save model
            model_path = await self._save_model(model, organization_id, product_id, variant_id, 'lightgbm')
            
            # Calculate forecast
            forecast = np.mean(y_pred)
            confidence_interval = [np.percentile(y_pred, 5), np.percentile(y_pred, 95)]
            
            return {
                'organization_id': organization_id,
                'product_id': product_id,
                'variant_id': variant_id,
                'model_type': 'lightgbm',
                'model_version': 'v1.0',
                'features': list(range(X.shape[1])),  # Feature indices
                'hyperparameters': params,
                'metrics': metrics,
                'forecast': forecast,
                'confidence_interval': confidence_interval,
                'model_path': model_path,
                'pdp_data': pdp_data,
                'created_at': datetime.now(timezone.utc),
                'updated_at': datetime.now(timezone.utc)
            }
            
        except Exception as e:
            logger.error(f"LightGBM training failed: {e}")
            raise
    
    async def _train_xgboost_model(self, X: np.ndarray, y: np.ndarray, 
                                 organization_id: str, product_id: str, variant_id: str) -> Optional[Dict]:
        """Train XGBoost model for demand forecasting"""
        try:
            # Split data
            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=0.2, random_state=42
            )
            
            # XGBoost parameters
            params = {
                'objective': 'reg:squarederror',
                'eval_metric': 'rmse',
                'max_depth': 6,
                'learning_rate': 0.1,
                'subsample': 0.8,
                'colsample_bytree': 0.8,
                'random_state': 42
            }
            
            # Create datasets
            dtrain = xgb.DMatrix(X_train, label=y_train)
            dtest = xgb.DMatrix(X_test, label=y_test)
            
            # Train model
            model = xgb.train(
                params,
                dtrain,
                num_boost_round=1000,
                evals=[(dtest, 'test')],
                early_stopping_rounds=50,
                verbose_eval=False
            )
            
            # Make predictions
            y_pred = model.predict(dtest)
            
            # Calculate metrics
            metrics = self._calculate_metrics(y_test, y_pred)
            
            # Generate PDP/ICE plots
            pdp_data = await self._generate_pdp_plots(model, X_test, organization_id, product_id, variant_id, 'xgboost')
            
            # Save model
            model_path = await self._save_model(model, organization_id, product_id, variant_id, 'xgboost')
            
            # Calculate forecast
            forecast = np.mean(y_pred)
            confidence_interval = [np.percentile(y_pred, 5), np.percentile(y_pred, 95)]
            
            return {
                'organization_id': organization_id,
                'product_id': product_id,
                'variant_id': variant_id,
                'model_type': 'xgboost',
                'model_version': 'v1.0',
                'features': list(range(X.shape[1])),  # Feature indices
                'hyperparameters': params,
                'metrics': metrics,
                'forecast': forecast,
                'confidence_interval': confidence_interval,
                'model_path': model_path,
                'pdp_data': pdp_data,
                'created_at': datetime.now(timezone.utc),
                'updated_at': datetime.now(timezone.utc)
            }
            
        except Exception as e:
            logger.error(f"XGBoost training failed: {e}")
            raise
    
    def _calculate_metrics(self, y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
        """Calculate model performance metrics"""
        return {
            'rmse': np.sqrt(mean_squared_error(y_true, y_pred)),
            'mae': mean_absolute_error(y_true, y_pred),
            'r2_score': r2_score(y_true, y_pred),
            'mape': np.mean(np.abs((y_true - y_pred) / y_true)) * 100
        }
    
    async def _generate_pdp_plots(self, model, X_test: np.ndarray, organization_id: str, 
                                product_id: str, variant_id: str, model_type: str) -> Dict:
        """Generate Partial Dependence Plots (PDP) and Individual Conditional Expectation (ICE) plots"""
        try:
            # Select important features for PDP
            n_features = min(5, X_test.shape[1])  # Top 5 features
            
            if model_type == 'lightgbm':
                feature_importance = model.feature_importance(importance_type='gain')
            else:  # xgboost
                feature_importance = model.get_score(importance_type='gain')
                feature_importance = [feature_importance.get(f'f{i}', 0) for i in range(X_test.shape[1])]
            
            # Get top features
            top_features = np.argsort(feature_importance)[-n_features:]
            
            pdp_data = {}
            
            for i, feature_idx in enumerate(top_features):
                # Generate PDP
                feature_values = np.linspace(X_test[:, feature_idx].min(), 
                                           X_test[:, feature_idx].max(), 50)
                
                pdp_values = []
                for value in feature_values:
                    X_temp = X_test.copy()
                    X_temp[:, feature_idx] = value
                    
                    if model_type == 'lightgbm':
                        pred = model.predict(X_temp)
                    else:  # xgboost
                        dtemp = xgb.DMatrix(X_temp)
                        pred = model.predict(dtemp)
                    
                    pdp_values.append(np.mean(pred))
                
                pdp_data[f'feature_{feature_idx}'] = {
                    'feature_values': feature_values.tolist(),
                    'pdp_values': pdp_values
                }
            
            # Save PDP plot
            plot_path = await self._save_pdp_plot(pdp_data, organization_id, product_id, variant_id, model_type)
            
            return {
                'plot_path': plot_path,
                'feature_importance': feature_importance.tolist(),
                'top_features': top_features.tolist()
            }
            
        except Exception as e:
            logger.error(f"PDP generation failed: {e}")
            return {}
    
    async def _save_pdp_plot(self, pdp_data: Dict, organization_id: str, 
                           product_id: str, variant_id: str, model_type: str) -> str:
        """Save PDP plot to storage"""
        try:
            # Create plot
            fig, axes = plt.subplots(1, len(pdp_data), figsize=(5*len(pdp_data), 4))
            if len(pdp_data) == 1:
                axes = [axes]
            
            for i, (feature_name, data) in enumerate(pdp_data.items()):
                axes[i].plot(data['feature_values'], data['pdp_values'])
                axes[i].set_title(f'PDP - Feature {feature_name}')
                axes[i].set_xlabel('Feature Value')
                axes[i].set_ylabel('Predicted Demand')
            
            plt.tight_layout()
            
            # Save plot
            plot_key = f"plots/{organization_id}/{product_id}/{variant_id}/pdp_{model_type}.png"
            
            # Convert plot to bytes
            import io
            buf = io.BytesIO()
            plt.savefig(buf, format='png', dpi=300, bbox_inches='tight')
            buf.seek(0)
            
            # Upload to storage
            await self.storage_client.upload_file(
                plot_key,
                buf.getvalue(),
                'image/png'
            )
            
            plt.close()
            
            return plot_key
            
        except Exception as e:
            logger.error(f"Failed to save PDP plot: {e}")
            return ""
    
    async def _save_model(self, model, organization_id: str, product_id: str, 
                         variant_id: str, model_type: str) -> str:
        """Save trained model to storage"""
        try:
            # Serialize model
            model_bytes = joblib.dumps(model)
            
            # Save to storage
            model_key = f"models/{organization_id}/{product_id}/{variant_id}/demand_{model_type}.joblib"
            
            await self.storage_client.upload_file(
                model_key,
                model_bytes,
                'application/octet-stream'
            )
            
            return model_key
            
        except Exception as e:
            logger.error(f"Failed to save model: {e}")
            return ""
    
    async def _store_demand_results(self, demand_results: List[Dict]):
        """Store demand results in PostgreSQL"""
        logger.info("Storing demand results in PostgreSQL...")
        
        if not demand_results:
            return
        
        async with self.postgres_pool.acquire() as conn:
            for result in demand_results:
                await conn.execute("""
                    INSERT INTO modeling.demand_models (
                        organization_id, product_id, variant_id, model_type,
                        model_version, features, hyperparameters, metrics,
                        forecast, confidence_interval, model_path, created_at, updated_at
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                    ON CONFLICT (organization_id, product_id, variant_id)
                    DO UPDATE SET
                        model_type = EXCLUDED.model_type,
                        model_version = EXCLUDED.model_version,
                        features = EXCLUDED.features,
                        hyperparameters = EXCLUDED.hyperparameters,
                        metrics = EXCLUDED.metrics,
                        forecast = EXCLUDED.forecast,
                        confidence_interval = EXCLUDED.confidence_interval,
                        model_path = EXCLUDED.model_path,
                        updated_at = EXCLUDED.updated_at
                """, *result.values())
        
        logger.info(f"Stored {len(demand_results)} demand results")
    
    async def _store_demand_events(self, demand_results: List[Dict]):
        """Store demand events in ClickHouse"""
        logger.info("Storing demand events in ClickHouse...")
        
        if not demand_results:
            return
        
        # Prepare data for ClickHouse
        events_data = []
        for result in demand_results:
            event_record = {
                'organization_id': result['organization_id'],
                'product_id': result['product_id'],
                'variant_id': result['variant_id'],
                'model_type': result['model_type'],
                'model_version': result['model_version'],
                'forecast': result['forecast'],
                'confidence_lower': result['confidence_interval'][0],
                'confidence_upper': result['confidence_interval'][1],
                'rmse': result['metrics']['rmse'],
                'mae': result['metrics']['mae'],
                'r2_score': result['metrics']['r2_score'],
                'mape': result['metrics']['mape'],
                'event_date': datetime.now(timezone.utc).date().isoformat(),
                'created_at': datetime.now(timezone.utc).isoformat()
            }
            events_data.append(event_record)
        
        # Insert into ClickHouse
        if events_data:
            self.clickhouse_client.insert('demand_events', events_data)
            logger.info(f"Stored {len(events_data)} demand events")
    
    async def listen_for_messages(self):
        """Listen for NATS messages"""
        logger.info("Starting to listen for demand forecasting messages...")
        
        async def handle_demand_request(msg):
            data = json.loads(msg.data.decode())
            await self.process_demand_forecasting(
                data['organization_id'],
                data.get('product_ids')
            )
        
        # Subscribe to NATS subjects
        await self.nats_client.subscribe(EVENT_SUBJECTS['MODEL_DEMAND'], cb=handle_demand_request)
        
        logger.info("Listening for demand forecasting messages...")
        
        # Keep the worker running
        while True:
            await asyncio.sleep(1)

async def main():
    """Main entry point"""
    worker = DemandWorker()
    await worker.initialize()
    await worker.listen_for_messages()

if __name__ == "__main__":
    asyncio.run(main())
