#!/usr/bin/env python3
"""
Ingest Worker - Handles data import from Shopify and CSV files
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Any
import csv
import io

import nats
import asyncpg
import clickhouse_connect
from shopify import Session, Client
import pandas as pd
from pydantic import BaseModel, ValidationError
import redis.asyncio as redis

# Add the workers directory to the path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from shared.models import (
    ProductData, VariantData, OrderData, InventoryData, 
    CompetitorData, PriceData, DataValidationError
)
from shared.database import get_postgres_pool, get_clickhouse_client
from shared.messaging import get_nats_client, publish_event
from shared.storage import get_storage_client
from shared.config import get_config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class IngestWorker:
    """Handles data ingestion from various sources"""
    
    def __init__(self):
        self.config = get_config()
        self.postgres_pool = None
        self.clickhouse_client = None
        self.nats_client = None
        self.redis_client = None
        self.storage_client = None
        
    async def initialize(self):
        """Initialize database connections and messaging"""
        logger.info("Initializing Ingest Worker...")
        
        # Initialize database connections
        self.postgres_pool = await get_postgres_pool()
        self.clickhouse_client = get_clickhouse_client()
        
        # Initialize messaging
        self.nats_client = await get_nats_client()
        
        # Initialize Redis for caching
        self.redis_client = redis.from_url(self.config.redis_url)
        
        # Initialize storage client
        self.storage_client = get_storage_client()
        
        logger.info("Ingest Worker initialized successfully")
    
    async def process_shopify_import(self, organization_id: str, shop_domain: str, access_token: str):
        """Import data from Shopify"""
        logger.info(f"Starting Shopify import for organization {organization_id}")
        
        try:
            # Initialize Shopify session
            session = Session(shop_domain, access_token)
            client = Client(session)
            
            # Import products and variants
            await self._import_shopify_products(client, organization_id)
            
            # Import orders
            await self._import_shopify_orders(client, organization_id)
            
            # Import inventory
            await self._import_shopify_inventory(client, organization_id)
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                "ingest.completed",
                {
                    "organization_id": organization_id,
                    "source": "shopify",
                    "status": "completed",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"Shopify import completed for organization {organization_id}")
            
        except Exception as e:
            logger.error(f"Shopify import failed: {str(e)}")
            await publish_event(
                self.nats_client,
                "ingest.failed",
                {
                    "organization_id": organization_id,
                    "source": "shopify",
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            raise
    
    async def _import_shopify_products(self, client: Client, organization_id: str):
        """Import products and variants from Shopify"""
        logger.info("Importing Shopify products...")
        
        # Get products from Shopify
        products = client.Product.find()
        
        for shopify_product in products:
            try:
                # Validate and transform product data
                product_data = ProductData(
                    organization_id=organization_id,
                    product_id=str(shopify_product.id),
                    name=shopify_product.title,
                    description=shopify_product.body_html or "",
                    vendor=shopify_product.vendor or "",
                    product_type=shopify_product.product_type or "",
                    tags=shopify_product.tags.split(",") if shopify_product.tags else [],
                    status=shopify_product.status,
                    created_at=shopify_product.created_at,
                    updated_at=shopify_product.updated_at
                )
                
                # Insert into PostgreSQL
                async with self.postgres_pool.acquire() as conn:
                    await conn.execute("""
                        INSERT INTO catalog.products (
                            organization_id, product_id, name, description, vendor,
                            product_type, tags, status, created_at, updated_at
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                        ON CONFLICT (organization_id, product_id) 
                        DO UPDATE SET
                            name = EXCLUDED.name,
                            description = EXCLUDED.description,
                            vendor = EXCLUDED.vendor,
                            product_type = EXCLUDED.product_type,
                            tags = EXCLUDED.tags,
                            status = EXCLUDED.status,
                            updated_at = EXCLUDED.updated_at
                    """, *product_data.dict().values())
                
                # Import variants
                for shopify_variant in shopify_product.variants:
                    variant_data = VariantData(
                        organization_id=organization_id,
                        product_id=str(shopify_product.id),
                        variant_id=str(shopify_variant.id),
                        sku=shopify_variant.sku or "",
                        title=shopify_variant.title,
                        price=Decimal(str(shopify_variant.price)),
                        compare_at_price=Decimal(str(shopify_variant.compare_at_price)) if shopify_variant.compare_at_price else None,
                        weight=shopify_variant.weight or 0,
                        weight_unit=shopify_variant.weight_unit or "kg",
                        inventory_quantity=shopify_variant.inventory_quantity or 0,
                        inventory_policy=shopify_variant.inventory_policy or "deny",
                        fulfillment_service=shopify_variant.fulfillment_service or "manual",
                        inventory_management=shopify_variant.inventory_management or "shopify",
                        option1=shopify_variant.option1,
                        option2=shopify_variant.option2,
                        option3=shopify_variant.option3,
                        created_at=shopify_variant.created_at,
                        updated_at=shopify_variant.updated_at
                    )
                    
                    # Insert variant into PostgreSQL
                    async with self.postgres_pool.acquire() as conn:
                        await conn.execute("""
                            INSERT INTO catalog.variants (
                                organization_id, product_id, variant_id, sku, title,
                                price, compare_at_price, weight, weight_unit,
                                inventory_quantity, inventory_policy, fulfillment_service,
                                inventory_management, option1, option2, option3,
                                created_at, updated_at
                            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18)
                            ON CONFLICT (organization_id, product_id, variant_id)
                            DO UPDATE SET
                                sku = EXCLUDED.sku,
                                title = EXCLUDED.title,
                                price = EXCLUDED.price,
                                compare_at_price = EXCLUDED.compare_at_price,
                                weight = EXCLUDED.weight,
                                weight_unit = EXCLUDED.weight_unit,
                                inventory_quantity = EXCLUDED.inventory_quantity,
                                inventory_policy = EXCLUDED.inventory_policy,
                                fulfillment_service = EXCLUDED.fulfillment_service,
                                inventory_management = EXCLUDED.inventory_management,
                                option1 = EXCLUDED.option1,
                                option2 = EXCLUDED.option2,
                                option3 = EXCLUDED.option3,
                                updated_at = EXCLUDED.updated_at
                        """, *variant_data.dict().values())
                    
                    # Insert into ClickHouse for analytics
                    self.clickhouse_client.insert("product_events", [{
                        "organization_id": organization_id,
                        "product_id": str(shopify_product.id),
                        "variant_id": str(shopify_variant.id),
                        "product_name": shopify_product.title,
                        "variant_name": shopify_variant.title,
                        "price": float(shopify_variant.price),
                        "inventory_quantity": shopify_variant.inventory_quantity or 0,
                        "event_date": datetime.now(timezone.utc).date().isoformat(),
                        "created_at": datetime.now(timezone.utc).isoformat()
                    }])
                
            except ValidationError as e:
                logger.error(f"Validation error for product {shopify_product.id}: {e}")
                continue
            except Exception as e:
                logger.error(f"Error importing product {shopify_product.id}: {e}")
                continue
    
    async def _import_shopify_orders(self, client: Client, organization_id: str):
        """Import orders from Shopify"""
        logger.info("Importing Shopify orders...")
        
        # Get orders from Shopify (last 30 days by default)
        orders = client.Order.find(created_at_min=datetime.now(timezone.utc).replace(day=1))
        
        for shopify_order in orders:
            try:
                order_data = OrderData(
                    organization_id=organization_id,
                    order_id=str(shopify_order.id),
                    order_number=shopify_order.order_number,
                    customer_id=str(shopify_order.customer.id) if shopify_order.customer else None,
                    email=shopify_order.email,
                    total_price=Decimal(str(shopify_order.total_price)),
                    subtotal_price=Decimal(str(shopify_order.subtotal_price)),
                    total_tax=Decimal(str(shopify_order.total_tax)),
                    currency=shopify_order.currency,
                    financial_status=shopify_order.financial_status,
                    fulfillment_status=shopify_order.fulfillment_status,
                    created_at=shopify_order.created_at,
                    updated_at=shopify_order.updated_at
                )
                
                # Insert order into PostgreSQL
                async with self.postgres_pool.acquire() as conn:
                    await conn.execute("""
                        INSERT INTO history.orders (
                            organization_id, order_id, order_number, customer_id,
                            email, total_price, subtotal_price, total_tax,
                            currency, financial_status, fulfillment_status,
                            created_at, updated_at
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                        ON CONFLICT (organization_id, order_id)
                        DO UPDATE SET
                            order_number = EXCLUDED.order_number,
                            customer_id = EXCLUDED.customer_id,
                            email = EXCLUDED.email,
                            total_price = EXCLUDED.total_price,
                            subtotal_price = EXCLUDED.subtotal_price,
                            total_tax = EXCLUDED.total_tax,
                            currency = EXCLUDED.currency,
                            financial_status = EXCLUDED.financial_status,
                            fulfillment_status = EXCLUDED.fulfillment_status,
                            updated_at = EXCLUDED.updated_at
                    """, *order_data.dict().values())
                
                # Import line items
                for line_item in shopify_order.line_items:
                    # Insert into ClickHouse for analytics
                    self.clickhouse_client.insert("order_events", [{
                        "organization_id": organization_id,
                        "order_id": str(shopify_order.id),
                        "product_id": str(line_item.product_id),
                        "variant_id": str(line_item.variant_id),
                        "quantity": line_item.quantity,
                        "unit_price": float(line_item.price),
                        "total_price": float(line_item.price) * line_item.quantity,
                        "revenue": float(line_item.price) * line_item.quantity,
                        "cost": 0,  # Will be calculated by feature worker
                        "currency": shopify_order.currency,
                        "event_date": shopify_order.created_at.date().isoformat(),
                        "created_at": shopify_order.created_at.isoformat()
                    }])
                
            except ValidationError as e:
                logger.error(f"Validation error for order {shopify_order.id}: {e}")
                continue
            except Exception as e:
                logger.error(f"Error importing order {shopify_order.id}: {e}")
                continue
    
    async def _import_shopify_inventory(self, client: Client, organization_id: str):
        """Import inventory levels from Shopify"""
        logger.info("Importing Shopify inventory...")
        
        # Get inventory levels
        inventory_levels = client.InventoryLevel.find()
        
        for inventory_level in inventory_levels:
            try:
                inventory_data = InventoryData(
                    organization_id=organization_id,
                    variant_id=str(inventory_level.inventory_item_id),
                    location_id=str(inventory_level.location_id),
                    available=inventory_level.available,
                    updated_at=datetime.now(timezone.utc)
                )
                
                # Insert into PostgreSQL
                async with self.postgres_pool.acquire() as conn:
                    await conn.execute("""
                        INSERT INTO catalog.inventory (
                            organization_id, variant_id, location_id, available, updated_at
                        ) VALUES ($1, $2, $3, $4, $5)
                        ON CONFLICT (organization_id, variant_id, location_id)
                        DO UPDATE SET
                            available = EXCLUDED.available,
                            updated_at = EXCLUDED.updated_at
                    """, *inventory_data.dict().values())
                
                # Insert into ClickHouse
                self.clickhouse_client.insert("inventory_events", [{
                    "organization_id": organization_id,
                    "variant_id": str(inventory_level.inventory_item_id),
                    "location_id": str(inventory_level.location_id),
                    "available": inventory_level.available,
                    "event_date": datetime.now(timezone.utc).date().isoformat(),
                    "created_at": datetime.now(timezone.utc).isoformat()
                }])
                
            except ValidationError as e:
                logger.error(f"Validation error for inventory {inventory_level.inventory_item_id}: {e}")
                continue
            except Exception as e:
                logger.error(f"Error importing inventory {inventory_level.inventory_item_id}: {e}")
                continue
    
    async def process_csv_import(self, organization_id: str, file_key: str, data_type: str):
        """Process CSV file import"""
        logger.info(f"Processing CSV import for {data_type} from {file_key}")
        
        try:
            # Download file from storage
            file_content = await self.storage_client.download_file(file_key)
            
            # Parse CSV based on data type
            if data_type == "prices":
                await self._process_prices_csv(file_content, organization_id)
            elif data_type == "orders":
                await self._process_orders_csv(file_content, organization_id)
            elif data_type == "inventory":
                await self._process_inventory_csv(file_content, organization_id)
            elif data_type == "competitors":
                await self._process_competitors_csv(file_content, organization_id)
            else:
                raise ValueError(f"Unsupported data type: {data_type}")
            
            # Publish completion event
            await publish_event(
                self.nats_client,
                "ingest.completed",
                {
                    "organization_id": organization_id,
                    "source": f"csv_{data_type}",
                    "status": "completed",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            
            logger.info(f"CSV import completed for {data_type}")
            
        except Exception as e:
            logger.error(f"CSV import failed for {data_type}: {str(e)}")
            await publish_event(
                self.nats_client,
                "ingest.failed",
                {
                    "organization_id": organization_id,
                    "source": f"csv_{data_type}",
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            )
            raise
    
    async def _process_prices_csv(self, file_content: bytes, organization_id: str):
        """Process prices CSV file"""
        df = pd.read_csv(io.BytesIO(file_content))
        
        for _, row in df.iterrows():
            try:
                # Normalize currency
                price = self._normalize_currency(row['price'], row.get('currency', 'USD'))
                
                price_data = PriceData(
                    organization_id=organization_id,
                    product_id=str(row['product_id']),
                    variant_id=str(row['variant_id']),
                    price=price,
                    currency='USD',  # Normalized to USD
                    effective_date=pd.to_datetime(row['effective_date']).date(),
                    created_at=datetime.now(timezone.utc)
                )
                
                # Insert into PostgreSQL
                async with self.postgres_pool.acquire() as conn:
                    await conn.execute("""
                        INSERT INTO catalog.prices (
                            organization_id, product_id, variant_id, price, currency,
                            effective_date, created_at
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7)
                        ON CONFLICT (organization_id, product_id, variant_id, effective_date)
                        DO UPDATE SET
                            price = EXCLUDED.price,
                            currency = EXCLUDED.currency,
                            created_at = EXCLUDED.created_at
                    """, *price_data.dict().values())
                
                # Insert into ClickHouse
                self.clickhouse_client.insert("price_events", [{
                    "organization_id": organization_id,
                    "product_id": str(row['product_id']),
                    "variant_id": str(row['variant_id']),
                    "old_price": 0,  # Will be filled by feature worker
                    "new_price": float(price),
                    "price_changed": 1,
                    "event_date": price_data.effective_date.isoformat(),
                    "created_at": datetime.now(timezone.utc).isoformat()
                }])
                
            except Exception as e:
                logger.error(f"Error processing price row: {e}")
                continue
    
    async def _process_orders_csv(self, file_content: bytes, organization_id: str):
        """Process orders CSV file"""
        df = pd.read_csv(io.BytesIO(file_content))
        
        for _, row in df.iterrows():
            try:
                # Normalize currency
                total_price = self._normalize_currency(row['total_price'], row.get('currency', 'USD'))
                
                order_data = OrderData(
                    organization_id=organization_id,
                    order_id=str(row['order_id']),
                    order_number=str(row['order_number']),
                    customer_id=str(row['customer_id']) if pd.notna(row.get('customer_id')) else None,
                    email=row['email'],
                    total_price=total_price,
                    subtotal_price=total_price,  # Simplified
                    total_tax=Decimal('0'),
                    currency='USD',
                    financial_status=row.get('financial_status', 'paid'),
                    fulfillment_status=row.get('fulfillment_status', 'fulfilled'),
                    created_at=pd.to_datetime(row['created_at']),
                    updated_at=datetime.now(timezone.utc)
                )
                
                # Insert into PostgreSQL
                async with self.postgres_pool.acquire() as conn:
                    await conn.execute("""
                        INSERT INTO history.orders (
                            organization_id, order_id, order_number, customer_id,
                            email, total_price, subtotal_price, total_tax,
                            currency, financial_status, fulfillment_status,
                            created_at, updated_at
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                        ON CONFLICT (organization_id, order_id)
                        DO UPDATE SET
                            order_number = EXCLUDED.order_number,
                            customer_id = EXCLUDED.customer_id,
                            email = EXCLUDED.email,
                            total_price = EXCLUDED.total_price,
                            subtotal_price = EXCLUDED.subtotal_price,
                            total_tax = EXCLUDED.total_tax,
                            currency = EXCLUDED.currency,
                            financial_status = EXCLUDED.financial_status,
                            fulfillment_status = EXCLUDED.fulfillment_status,
                            updated_at = EXCLUDED.updated_at
                    """, *order_data.dict().values())
                
                # Insert into ClickHouse
                self.clickhouse_client.insert("order_events", [{
                    "organization_id": organization_id,
                    "order_id": str(row['order_id']),
                    "product_id": str(row['product_id']),
                    "variant_id": str(row['variant_id']),
                    "quantity": int(row['quantity']),
                    "unit_price": float(row['unit_price']),
                    "total_price": float(row['total_price']),
                    "revenue": float(row['total_price']),
                    "cost": 0,  # Will be calculated by feature worker
                    "currency": 'USD',
                    "event_date": order_data.created_at.date().isoformat(),
                    "created_at": order_data.created_at.isoformat()
                }])
                
            except Exception as e:
                logger.error(f"Error processing order row: {e}")
                continue
    
    async def _process_inventory_csv(self, file_content: bytes, organization_id: str):
        """Process inventory CSV file"""
        df = pd.read_csv(io.BytesIO(file_content))
        
        for _, row in df.iterrows():
            try:
                inventory_data = InventoryData(
                    organization_id=organization_id,
                    variant_id=str(row['variant_id']),
                    location_id=str(row['location_id']),
                    available=int(row['available']),
                    updated_at=datetime.now(timezone.utc)
                )
                
                # Insert into PostgreSQL
                async with self.postgres_pool.acquire() as conn:
                    await conn.execute("""
                        INSERT INTO catalog.inventory (
                            organization_id, variant_id, location_id, available, updated_at
                        ) VALUES ($1, $2, $3, $4, $5)
                        ON CONFLICT (organization_id, variant_id, location_id)
                        DO UPDATE SET
                            available = EXCLUDED.available,
                            updated_at = EXCLUDED.updated_at
                    """, *inventory_data.dict().values())
                
                # Insert into ClickHouse
                self.clickhouse_client.insert("inventory_events", [{
                    "organization_id": organization_id,
                    "variant_id": str(row['variant_id']),
                    "location_id": str(row['location_id']),
                    "available": int(row['available']),
                    "event_date": datetime.now(timezone.utc).date().isoformat(),
                    "created_at": datetime.now(timezone.utc).isoformat()
                }])
                
            except Exception as e:
                logger.error(f"Error processing inventory row: {e}")
                continue
    
    async def _process_competitors_csv(self, file_content: bytes, organization_id: str):
        """Process competitors CSV file"""
        df = pd.read_csv(io.BytesIO(file_content))
        
        for _, row in df.iterrows():
            try:
                # Normalize currency
                competitor_price = self._normalize_currency(row['competitor_price'], row.get('currency', 'USD'))
                
                competitor_data = CompetitorData(
                    organization_id=organization_id,
                    product_id=str(row['product_id']),
                    competitor_name=row['competitor_name'],
                    competitor_price=competitor_price,
                    currency='USD',
                    source=row.get('source', 'manual'),
                    collected_at=pd.to_datetime(row['collected_at']),
                    created_at=datetime.now(timezone.utc)
                )
                
                # Insert into PostgreSQL
                async with self.postgres_pool.acquire() as conn:
                    await conn.execute("""
                        INSERT INTO catalog.competitors (
                            organization_id, product_id, competitor_name, competitor_price,
                            currency, source, collected_at, created_at
                        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                        ON CONFLICT (organization_id, product_id, competitor_name, collected_at)
                        DO UPDATE SET
                            competitor_price = EXCLUDED.competitor_price,
                            currency = EXCLUDED.currency,
                            source = EXCLUDED.source,
                            created_at = EXCLUDED.created_at
                    """, *competitor_data.dict().values())
                
                # Insert into ClickHouse
                self.clickhouse_client.insert("competitor_events", [{
                    "organization_id": organization_id,
                    "product_id": str(row['product_id']),
                    "competitor_name": row['competitor_name'],
                    "competitor_price": float(competitor_price),
                    "currency": 'USD',
                    "source": row.get('source', 'manual'),
                    "event_date": competitor_data.collected_at.date().isoformat(),
                    "created_at": competitor_data.collected_at.isoformat()
                }])
                
            except Exception as e:
                logger.error(f"Error processing competitor row: {e}")
                continue
    
    def _normalize_currency(self, amount: float, currency: str) -> Decimal:
        """Normalize currency to USD using exchange rates"""
        # This is a simplified implementation
        # In production, you would use a real exchange rate service
        exchange_rates = {
            'USD': 1.0,
            'EUR': 1.1,
            'GBP': 1.3,
            'CAD': 0.75,
            'AUD': 0.65,
        }
        
        rate = exchange_rates.get(currency.upper(), 1.0)
        return Decimal(str(amount * rate)).quantize(Decimal('0.01'))
    
    async def listen_for_messages(self):
        """Listen for NATS messages"""
        logger.info("Starting to listen for ingest messages...")
        
        async def handle_shopify_import(msg):
            data = json.loads(msg.data.decode())
            await self.process_shopify_import(
                data['organization_id'],
                data['shop_domain'],
                data['access_token']
            )
        
        async def handle_csv_import(msg):
            data = json.loads(msg.data.decode())
            await self.process_csv_import(
                data['organization_id'],
                data['file_key'],
                data['data_type']
            )
        
        # Subscribe to NATS subjects
        await self.nats_client.subscribe("ingest.shopify", cb=handle_shopify_import)
        await self.nats_client.subscribe("ingest.csv", cb=handle_csv_import)
        
        logger.info("Listening for ingest messages...")
        
        # Keep the worker running
        while True:
            await asyncio.sleep(1)

async def main():
    """Main entry point"""
    worker = IngestWorker()
    await worker.initialize()
    await worker.listen_for_messages()

if __name__ == "__main__":
    asyncio.run(main())
