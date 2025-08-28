"""
Shared NATS messaging utilities
"""

import json
import logging
import os
from typing import Optional, Dict, Any
import nats

logger = logging.getLogger(__name__)

# Global NATS client
_nats_client: Optional[nats.NatsClient] = None

async def get_nats_client() -> nats.NatsClient:
    """Get or create NATS client"""
    global _nats_client
    
    if _nats_client is None:
        nats_url = os.getenv('NATS_URL', 'nats://localhost:4222')
        
        _nats_client = await nats.connect(nats_url)
        logger.info(f"NATS client connected to {nats_url}")
    
    return _nats_client

async def publish_event(client: nats.NatsClient, subject: str, data: Dict[str, Any]):
    """Publish event to NATS"""
    try:
        message = json.dumps(data)
        await client.publish(subject, message.encode())
        logger.debug(f"Published event to {subject}: {data}")
    except Exception as e:
        logger.error(f"Failed to publish event to {subject}: {e}")
        raise

async def request_response(client: nats.NatsClient, subject: str, data: Dict[str, Any], timeout: float = 30.0) -> Dict[str, Any]:
    """Send request and wait for response"""
    try:
        message = json.dumps(data)
        response = await client.request(subject, message.encode(), timeout=timeout)
        return json.loads(response.data.decode())
    except Exception as e:
        logger.error(f"Failed to send request to {subject}: {e}")
        raise

async def subscribe_to_events(client: nats.NatsClient, subject: str, callback):
    """Subscribe to events"""
    try:
        await client.subscribe(subject, cb=callback)
        logger.info(f"Subscribed to {subject}")
    except Exception as e:
        logger.error(f"Failed to subscribe to {subject}: {e}")
        raise

async def close_nats_client():
    """Close NATS client"""
    global _nats_client
    
    if _nats_client:
        await _nats_client.close()
        _nats_client = None
        logger.info("NATS client closed")

# Event subjects
EVENT_SUBJECTS = {
    # Ingest events
    'INGEST_SHOPIFY': 'ingest.shopify',
    'INGEST_CSV': 'ingest.csv',
    'INGEST_COMPLETED': 'ingest.completed',
    'INGEST_FAILED': 'ingest.failed',
    
    # Feature engineering events
    'FEATURES_MAKE': 'features.make',
    'FEATURES_COMPLETED': 'features.completed',
    'FEATURES_FAILED': 'features.failed',
    
    # Elasticity modeling events
    'MODEL_ELASTICITY': 'model.elasticity',
    'ELASTICITY_COMPLETED': 'elasticity.completed',
    'ELASTICITY_FAILED': 'elasticity.failed',
    
    # Demand modeling events
    'MODEL_DEMAND': 'model.demand',
    'DEMAND_COMPLETED': 'demand.completed',
    'DEMAND_FAILED': 'demand.failed',
    
    # Optimization events
    'OPTIMIZE_RUN': 'optimize.run',
    'OPTIMIZE_COMPLETED': 'optimize.completed',
    'OPTIMIZE_FAILED': 'optimize.failed',
    
    # Publishing events
    'PUBLISH_SHOPIFY': 'publish.shopify',
    'PUBLISH_BIGCOMMERCE': 'publish.bigcommerce',
    'PUBLISH_COMPLETED': 'publish.completed',
    'PUBLISH_FAILED': 'publish.failed',
    
    # Reporting events
    'REPORT_MAKE': 'report.make',
    'REPORT_COMPLETED': 'report.completed',
    'REPORT_FAILED': 'report.failed',
    
    # Analytics events
    'ANALYTICS_UPDATE': 'analytics.update',
    'ANALYTICS_COMPLETED': 'analytics.completed',
    'ANALYTICS_FAILED': 'analytics.failed',
}
