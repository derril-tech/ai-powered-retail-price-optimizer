"""
Shared database connection utilities
"""

import os
import logging
from typing import Optional
import asyncpg
import clickhouse_connect

logger = logging.getLogger(__name__)

# Global connection pools
_postgres_pool: Optional[asyncpg.Pool] = None
_clickhouse_client: Optional[clickhouse_connect.driver.Client] = None

async def get_postgres_pool() -> asyncpg.Pool:
    """Get or create PostgreSQL connection pool"""
    global _postgres_pool
    
    if _postgres_pool is None:
        database_url = os.getenv('DATABASE_URL')
        if not database_url:
            raise ValueError("DATABASE_URL environment variable is required")
        
        _postgres_pool = await asyncpg.create_pool(
            database_url,
            min_size=5,
            max_size=20,
            command_timeout=60,
            server_settings={
                'application_name': 'retail_optimizer_worker'
            }
        )
        logger.info("PostgreSQL connection pool created")
    
    return _postgres_pool

def get_clickhouse_client() -> clickhouse_connect.driver.Client:
    """Get or create ClickHouse client"""
    global _clickhouse_client
    
    if _clickhouse_client is None:
        clickhouse_host = os.getenv('CLICKHOUSE_HOST', 'localhost')
        clickhouse_port = int(os.getenv('CLICKHOUSE_PORT', '8123'))
        clickhouse_user = os.getenv('CLICKHOUSE_USER', 'default')
        clickhouse_password = os.getenv('CLICKHOUSE_PASSWORD', '')
        clickhouse_database = os.getenv('CLICKHOUSE_DATABASE', 'retail_optimizer')
        
        _clickhouse_client = clickhouse_connect.get_client(
            host=clickhouse_host,
            port=clickhouse_port,
            user=clickhouse_user,
            password=clickhouse_password,
            database=clickhouse_database,
            settings={
                'use_numpy': True,
                'use_pandas_numpy': True,
                'use_pandas': True
            }
        )
        logger.info("ClickHouse client created")
    
    return _clickhouse_client

async def close_postgres_pool():
    """Close PostgreSQL connection pool"""
    global _postgres_pool
    
    if _postgres_pool:
        await _postgres_pool.close()
        _postgres_pool = None
        logger.info("PostgreSQL connection pool closed")

def close_clickhouse_client():
    """Close ClickHouse client"""
    global _clickhouse_client
    
    if _clickhouse_client:
        _clickhouse_client.close()
        _clickhouse_client = None
        logger.info("ClickHouse client closed")

async def health_check() -> dict:
    """Check database health"""
    health_status = {
        'postgres': False,
        'clickhouse': False
    }
    
    try:
        # Check PostgreSQL
        pool = await get_postgres_pool()
        async with pool.acquire() as conn:
            await conn.execute('SELECT 1')
        health_status['postgres'] = True
    except Exception as e:
        logger.error(f"PostgreSQL health check failed: {e}")
    
    try:
        # Check ClickHouse
        client = get_clickhouse_client()
        client.query('SELECT 1')
        health_status['clickhouse'] = True
    except Exception as e:
        logger.error(f"ClickHouse health check failed: {e}")
    
    return health_status
