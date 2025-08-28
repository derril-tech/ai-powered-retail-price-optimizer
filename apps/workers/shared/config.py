"""
Shared configuration utilities
"""

import os
from typing import Optional
from dataclasses import dataclass

@dataclass
class Config:
    """Application configuration"""
    
    # Database settings
    database_url: str
    clickhouse_host: str = 'localhost'
    clickhouse_port: int = 8123
    clickhouse_user: str = 'default'
    clickhouse_password: str = ''
    clickhouse_database: str = 'retail_optimizer'
    
    # Redis settings
    redis_url: str = 'redis://localhost:6379'
    
    # NATS settings
    nats_url: str = 'nats://localhost:4222'
    
    # Storage settings
    s3_endpoint_url: Optional[str] = None
    s3_access_key_id: Optional[str] = None
    s3_secret_access_key: Optional[str] = None
    s3_region: str = 'us-east-1'
    s3_bucket_name: str = 'retail-optimizer-data'
    
    # ML Model settings
    model_storage_path: str = '/tmp/models'
    feature_cache_ttl: int = 3600  # 1 hour
    
    # Optimization settings
    max_optimization_time: int = 300  # 5 minutes
    min_sample_size: int = 100
    confidence_threshold: float = 0.8
    
    # Monitoring settings
    prometheus_port: int = 9090
    sentry_dsn: Optional[str] = None
    
    # API settings
    api_timeout: int = 30
    max_retries: int = 3
    
    # Worker settings
    worker_concurrency: int = 4
    batch_size: int = 1000
    
    @classmethod
    def from_env(cls) -> 'Config':
        """Create config from environment variables"""
        return cls(
            # Database
            database_url=os.getenv('DATABASE_URL', 'postgresql://localhost/retail_optimizer'),
            clickhouse_host=os.getenv('CLICKHOUSE_HOST', 'localhost'),
            clickhouse_port=int(os.getenv('CLICKHOUSE_PORT', '8123')),
            clickhouse_user=os.getenv('CLICKHOUSE_USER', 'default'),
            clickhouse_password=os.getenv('CLICKHOUSE_PASSWORD', ''),
            clickhouse_database=os.getenv('CLICKHOUSE_DATABASE', 'retail_optimizer'),
            
            # Redis
            redis_url=os.getenv('REDIS_URL', 'redis://localhost:6379'),
            
            # NATS
            nats_url=os.getenv('NATS_URL', 'nats://localhost:4222'),
            
            # Storage
            s3_endpoint_url=os.getenv('S3_ENDPOINT_URL'),
            s3_access_key_id=os.getenv('S3_ACCESS_KEY_ID'),
            s3_secret_access_key=os.getenv('S3_SECRET_ACCESS_KEY'),
            s3_region=os.getenv('S3_REGION', 'us-east-1'),
            s3_bucket_name=os.getenv('S3_BUCKET_NAME', 'retail-optimizer-data'),
            
            # ML Model
            model_storage_path=os.getenv('MODEL_STORAGE_PATH', '/tmp/models'),
            feature_cache_ttl=int(os.getenv('FEATURE_CACHE_TTL', '3600')),
            
            # Optimization
            max_optimization_time=int(os.getenv('MAX_OPTIMIZATION_TIME', '300')),
            min_sample_size=int(os.getenv('MIN_SAMPLE_SIZE', '100')),
            confidence_threshold=float(os.getenv('CONFIDENCE_THRESHOLD', '0.8')),
            
            # Monitoring
            prometheus_port=int(os.getenv('PROMETHEUS_PORT', '9090')),
            sentry_dsn=os.getenv('SENTRY_DSN'),
            
            # API
            api_timeout=int(os.getenv('API_TIMEOUT', '30')),
            max_retries=int(os.getenv('MAX_RETRIES', '3')),
            
            # Worker
            worker_concurrency=int(os.getenv('WORKER_CONCURRENCY', '4')),
            batch_size=int(os.getenv('BATCH_SIZE', '1000')),
        )

# Global config instance
_config: Optional[Config] = None

def get_config() -> Config:
    """Get or create config instance"""
    global _config
    
    if _config is None:
        _config = Config.from_env()
    
    return _config
