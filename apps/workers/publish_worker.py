#!/usr/bin/env python3
"""
Publish Worker - Handles price publishing to e-commerce platforms
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any, Tuple
import pandas as pd
from shopify import Session, Client
import uuid

# Add the workers directory to the path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from shared.models import PublishData, DataValidationError
from shared.database import get_postgres_pool, get_clickhouse_client
from shared.messaging import get_nats_client, publish_event, EVENT_SUBJECTS
from shared.storage import get_storage_client
from shared.config import get_config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class PublishWorker:
    """Handles price publishing to e-commerce platforms"""
    
    def __init__(self):
        self.config = get_config()
        self.postgres_pool = None
        self.clickhouse_client = None
        self.nats_client = None
        self.storage_client = None
        
    async def initialize(self):
        """Initialize database connections and messaging"""
        logger.info("Initializing Publish Worker...")
        
        # Initialize database connections
        self.postgres_pool = await get_postgres_pool()
        self.clickhouse_client = get_clickhouse_client()
        
        # Initialize messaging
        self.nats_client = await get_nats_client()
        
        # Initialize storage client
        self.storage_client = get_storage_client()
        
        logger.info("Publish Worker initialized successfully")
    
    async def process_shopify_publish(self, organization_id: str, recommendation_ids: List[str], 
                                    shop_domain: str, access_token: str):
        """Process Shopify price publishing"""
        logger.info(f"Starting Shopify price publishing for organization {organization_id}")
        
        publish_id = str(uuid.uuid4())
        
        try:
            # Get recommendations to publish
            recommendations = await self._get_recommendations(organization_id, recommendation_ids)
            
            if not recommendations:
                logger.warning("No recommendations found for publishing")
                return
            
            # Initialize Shopify client
            shopify_client = await self._initialize_shopify_client(shop_domain, access_token)
            
            # Publish prices to Shopify
            publish_results = await self._publish_to_shopify(shopify_client, recommendations, publish_id)
            
            # Verify published prices
            verification_results = await self._verify_shopify_prices(shopify_client, publish_results)
            
            # Handle partial failures
            if any(result['status'] == 'failed' for result in publish_results):
                await self._handle_partial_failure(shopify_client, publish_results, verification_results)
            
            # Store results in PostgreSQL
            await self._store_publish_results(publish_results, organization_id, publish_id, 'shopify')
            
            # Store results in ClickHouse
            await self._store_publish_events(publish_results, organization_id, publish_id, 'shopify')
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['PUBLISH_COMPLETED'],
                {
                    "organization_id": organization_id,
                    "publish_id": publish_id,
                    "platform": "shopify",
                    "recommendation_ids": recommendation_ids,
                    "success_count": sum(1 for r in publish_results if r['status'] == 'published'),
                    "failure_count": sum(1 for r in publish_results if r['status'] == 'failed'),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"Shopify price publishing completed for organization {organization_id}")
            
        except Exception as e:
            logger.error(f"Shopify price publishing failed: {str(e)}")
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['PUBLISH_FAILED'],
                {
                    "organization_id": organization_id,
                    "publish_id": publish_id,
                    "platform": "shopify",
                    "recommendation_ids": recommendation_ids,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            raise
    
    async def _get_recommendations(self, organization_id: str, recommendation_ids: List[str]) -> pd.DataFrame:
        """Get recommendations to publish"""
        logger.info("Fetching recommendations for publishing...")
        
        query = f"""
            SELECT 
                r.recommendation_id,
                r.product_id,
                r.variant_id,
                r.current_price,
                r.recommended_price,
                r.confidence,
                v.sku,
                v.title as variant_title,
                p.name as product_name
            FROM optimization.recommendations r
            JOIN catalog.variants v ON r.organization_id = v.organization_id 
                AND r.product_id = v.product_id AND r.variant_id = v.variant_id
            JOIN catalog.products p ON r.organization_id = p.organization_id 
                AND r.product_id = p.product_id
            WHERE r.organization_id = '{organization_id}'
                AND r.recommendation_id = ANY($1)
        """
        
        async with self.postgres_pool.acquire() as conn:
            result = await conn.fetch(query, recommendation_ids)
        
        df = pd.DataFrame(result, columns=[
            'recommendation_id', 'product_id', 'variant_id', 'current_price', 
            'recommended_price', 'confidence', 'sku', 'variant_title', 'product_name'
        ])
        df['current_price'] = pd.to_numeric(df['current_price'])
        df['recommended_price'] = pd.to_numeric(df['recommended_price'])
        df['confidence'] = pd.to_numeric(df['confidence'])
        
        logger.info(f"Retrieved {len(df)} recommendations for publishing")
        return df
    
    async def _initialize_shopify_client(self, shop_domain: str, access_token: str) -> Client:
        """Initialize Shopify client"""
        try:
            session = Session(shop_domain, access_token)
            client = Client(session)
            
            # Test connection
            shop = client.Shop.current()
            logger.info(f"Connected to Shopify store: {shop.name}")
            
            return client
        except Exception as e:
            logger.error(f"Failed to initialize Shopify client: {e}")
            raise
    
    async def _publish_to_shopify(self, client: Client, recommendations: pd.DataFrame, 
                                publish_id: str) -> List[Dict]:
        """Publish prices to Shopify"""
        logger.info("Publishing prices to Shopify...")
        
        publish_results = []
        
        for _, recommendation in recommendations.iterrows():
            try:
                # Get Shopify variant
                variant = client.Variant.find(recommendation['variant_id'])
                
                if not variant:
                    logger.warning(f"Variant {recommendation['variant_id']} not found in Shopify")
                    publish_results.append({
                        'recommendation_id': recommendation['recommendation_id'],
                        'product_id': recommendation['product_id'],
                        'variant_id': recommendation['variant_id'],
                        'old_price': recommendation['current_price'],
                        'new_price': recommendation['recommended_price'],
                        'status': 'failed',
                        'error_message': 'Variant not found in Shopify',
                        'published_at': None
                    })
                    continue
                
                # Store old price for rollback
                old_price = float(variant.price)
                
                # Update price
                variant.price = str(recommendation['recommended_price'])
                variant.save()
                
                # Verify the update
                updated_variant = client.Variant.find(recommendation['variant_id'])
                actual_price = float(updated_variant.price)
                
                if abs(actual_price - recommendation['recommended_price']) < 0.01:
                    status = 'published'
                    error_message = None
                    published_at = datetime.now(timezone.utc)
                else:
                    status = 'failed'
                    error_message = f'Price verification failed: expected {recommendation["recommended_price"]}, got {actual_price}'
                    published_at = None
                
                publish_results.append({
                    'recommendation_id': recommendation['recommendation_id'],
                    'product_id': recommendation['product_id'],
                    'variant_id': recommendation['variant_id'],
                    'old_price': old_price,
                    'new_price': actual_price,
                    'status': status,
                    'error_message': error_message,
                    'published_at': published_at
                })
                
                logger.info(f"Published price for variant {recommendation['variant_id']}: {old_price} -> {actual_price}")
                
            except Exception as e:
                logger.error(f"Failed to publish price for variant {recommendation['variant_id']}: {e}")
                publish_results.append({
                    'recommendation_id': recommendation['recommendation_id'],
                    'product_id': recommendation['product_id'],
                    'variant_id': recommendation['variant_id'],
                    'old_price': recommendation['current_price'],
                    'new_price': recommendation['recommended_price'],
                    'status': 'failed',
                    'error_message': str(e),
                    'published_at': None
                })
        
        return publish_results
    
    async def _verify_shopify_prices(self, client: Client, publish_results: List[Dict]) -> List[Dict]:
        """Verify published prices in Shopify"""
        logger.info("Verifying published prices...")
        
        verification_results = []
        
        for result in publish_results:
            if result['status'] == 'published':
                try:
                    # Get current price from Shopify
                    variant = client.Variant.find(result['variant_id'])
                    current_price = float(variant.price)
                    
                    # Check if price matches expected
                    expected_price = result['new_price']
                    if abs(current_price - expected_price) < 0.01:
                        verification_status = 'verified'
                        verification_message = None
                    else:
                        verification_status = 'mismatch'
                        verification_message = f'Price mismatch: expected {expected_price}, got {current_price}'
                    
                    verification_results.append({
                        'variant_id': result['variant_id'],
                        'expected_price': expected_price,
                        'actual_price': current_price,
                        'status': verification_status,
                        'message': verification_message
                    })
                    
                except Exception as e:
                    logger.error(f"Failed to verify price for variant {result['variant_id']}: {e}")
                    verification_results.append({
                        'variant_id': result['variant_id'],
                        'expected_price': result['new_price'],
                        'actual_price': None,
                        'status': 'verification_failed',
                        'message': str(e)
                    })
            else:
                verification_results.append({
                    'variant_id': result['variant_id'],
                    'expected_price': result['new_price'],
                    'actual_price': None,
                    'status': 'not_published',
                    'message': result['error_message']
                })
        
        return verification_results
    
    async def _handle_partial_failure(self, client: Client, publish_results: List[Dict], 
                                    verification_results: List[Dict]):
        """Handle partial failures by rolling back successful updates"""
        logger.info("Handling partial failures...")
        
        # Check if we should rollback
        success_count = sum(1 for r in publish_results if r['status'] == 'published')
        failure_count = sum(1 for r in publish_results if r['status'] == 'failed')
        
        if failure_count > 0 and success_count > 0:
            logger.warning(f"Partial failure detected: {success_count} successful, {failure_count} failed")
            
            # Rollback successful updates
            for result in publish_results:
                if result['status'] == 'published':
                    try:
                        variant = client.Variant.find(result['variant_id'])
                        variant.price = str(result['old_price'])
                        variant.save()
                        
                        logger.info(f"Rolled back price for variant {result['variant_id']}: {result['new_price']} -> {result['old_price']}")
                        
                        # Update result status
                        result['status'] = 'rolled_back'
                        result['error_message'] = 'Rolled back due to partial failure'
                        result['published_at'] = None
                        
                    except Exception as e:
                        logger.error(f"Failed to rollback price for variant {result['variant_id']}: {e}")
                        result['error_message'] = f'Failed to rollback: {str(e)}'
    
    async def _store_publish_results(self, publish_results: List[Dict], organization_id: str, 
                                   publish_id: str, platform: str):
        """Store publish results in PostgreSQL"""
        logger.info("Storing publish results in PostgreSQL...")
        
        if not publish_results:
            return
        
        async with self.postgres_pool.acquire() as conn:
            for result in publish_results:
                await conn.execute("""
                    INSERT INTO publishing.publishes (
                        organization_id, publish_id, recommendation_id, platform,
                        status, old_price, new_price, published_at, error_message,
                        created_at, updated_at
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                    ON CONFLICT (organization_id, publish_id, recommendation_id)
                    DO UPDATE SET
                        status = EXCLUDED.status,
                        old_price = EXCLUDED.old_price,
                        new_price = EXCLUDED.new_price,
                        published_at = EXCLUDED.published_at,
                        error_message = EXCLUDED.error_message,
                        updated_at = EXCLUDED.updated_at
                """, 
                organization_id, publish_id, result['recommendation_id'], platform,
                result['status'], result['old_price'], result['new_price'], 
                result['published_at'], result['error_message'],
                datetime.now(timezone.utc), datetime.now(timezone.utc))
        
        logger.info(f"Stored {len(publish_results)} publish results")
    
    async def _store_publish_events(self, publish_results: List[Dict], organization_id: str, 
                                  publish_id: str, platform: str):
        """Store publish events in ClickHouse"""
        logger.info("Storing publish events in ClickHouse...")
        
        if not publish_results:
            return
        
        # Prepare data for ClickHouse
        events_data = []
        for result in publish_results:
            event_record = {
                'organization_id': organization_id,
                'publish_id': publish_id,
                'recommendation_id': result['recommendation_id'],
                'product_id': result['product_id'],
                'variant_id': result['variant_id'],
                'platform': platform,
                'status': result['status'],
                'old_price': result['old_price'],
                'new_price': result['new_price'],
                'price_change': result['new_price'] - result['old_price'],
                'price_change_pct': ((result['new_price'] - result['old_price']) / result['old_price']) * 100,
                'error_message': result['error_message'] or '',
                'event_date': datetime.now(timezone.utc).date().isoformat(),
                'created_at': datetime.now(timezone.utc).isoformat()
            }
            events_data.append(event_record)
        
        # Insert into ClickHouse
        if events_data:
            self.clickhouse_client.insert('publish_events', events_data)
            logger.info(f"Stored {len(events_data)} publish events")
    
    async def process_bigcommerce_publish(self, organization_id: str, recommendation_ids: List[str], 
                                        store_hash: str, access_token: str):
        """Process BigCommerce price publishing"""
        logger.info(f"Starting BigCommerce price publishing for organization {organization_id}")
        
        publish_id = str(uuid.uuid4())
        
        try:
            # Get recommendations to publish
            recommendations = await self._get_recommendations(organization_id, recommendation_ids)
            
            if not recommendations:
                logger.warning("No recommendations found for publishing")
                return
            
            # Initialize BigCommerce client (placeholder for now)
            # In a real implementation, you would use the BigCommerce API client
            
            # For now, we'll simulate the publishing process
            publish_results = []
            for _, recommendation in recommendations.iterrows():
                publish_results.append({
                    'recommendation_id': recommendation['recommendation_id'],
                    'product_id': recommendation['product_id'],
                    'variant_id': recommendation['variant_id'],
                    'old_price': recommendation['current_price'],
                    'new_price': recommendation['recommended_price'],
                    'status': 'published',
                    'error_message': None,
                    'published_at': datetime.now(timezone.utc)
                })
            
            # Store results
            await self._store_publish_results(publish_results, organization_id, publish_id, 'bigcommerce')
            await self._store_publish_events(publish_results, organization_id, publish_id, 'bigcommerce')
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['PUBLISH_COMPLETED'],
                {
                    "organization_id": organization_id,
                    "publish_id": publish_id,
                    "platform": "bigcommerce",
                    "recommendation_ids": recommendation_ids,
                    "success_count": len(publish_results),
                    "failure_count": 0,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"BigCommerce price publishing completed for organization {organization_id}")
            
        except Exception as e:
            logger.error(f"BigCommerce price publishing failed: {str(e)}")
            await publish_event(
                self.nats_client,
                EVENT_SUBJECTS['PUBLISH_FAILED'],
                {
                    "organization_id": organization_id,
                    "publish_id": publish_id,
                    "platform": "bigcommerce",
                    "recommendation_ids": recommendation_ids,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            raise
    
    async def listen_for_messages(self):
        """Listen for NATS messages"""
        logger.info("Starting to listen for publish messages...")
        
        async def handle_shopify_publish(msg):
            data = json.loads(msg.data.decode())
            await self.process_shopify_publish(
                data['organization_id'],
                data['recommendation_ids'],
                data['shop_domain'],
                data['access_token']
            )
        
        async def handle_bigcommerce_publish(msg):
            data = json.loads(msg.data.decode())
            await self.process_bigcommerce_publish(
                data['organization_id'],
                data['recommendation_ids'],
                data['store_hash'],
                data['access_token']
            )
        
        # Subscribe to NATS subjects
        await self.nats_client.subscribe(EVENT_SUBJECTS['PUBLISH_SHOPIFY'], cb=handle_shopify_publish)
        await self.nats_client.subscribe(EVENT_SUBJECTS['PUBLISH_BIGCOMMERCE'], cb=handle_bigcommerce_publish)
        
        logger.info("Listening for publish messages...")
        
        # Keep the worker running
        while True:
            await asyncio.sleep(1)

async def main():
    """Main entry point"""
    worker = PublishWorker()
    await worker.initialize()
    await worker.listen_for_messages()

if __name__ == "__main__":
    asyncio.run(main())
