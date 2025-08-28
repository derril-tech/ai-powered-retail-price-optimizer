"""
Shared storage utilities for S3-compatible object storage
"""

import os
import logging
from typing import Optional, Dict, Any
import boto3
from botocore.exceptions import ClientError
import io

logger = logging.getLogger(__name__)

class StorageClient:
    """S3-compatible storage client"""
    
    def __init__(self):
        self.s3_client = None
        self.bucket_name = os.getenv('S3_BUCKET_NAME', 'retail-optimizer-data')
        self._initialize_client()
    
    def _initialize_client(self):
        """Initialize S3 client"""
        endpoint_url = os.getenv('S3_ENDPOINT_URL')
        access_key = os.getenv('S3_ACCESS_KEY_ID')
        secret_key = os.getenv('S3_SECRET_ACCESS_KEY')
        region = os.getenv('S3_REGION', 'us-east-1')
        
        if endpoint_url:
            # Use MinIO or other S3-compatible storage
            self.s3_client = boto3.client(
                's3',
                endpoint_url=endpoint_url,
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key,
                region_name=region
            )
        else:
            # Use AWS S3
            self.s3_client = boto3.client(
                's3',
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key,
                region_name=region
            )
        
        logger.info(f"Storage client initialized for bucket: {self.bucket_name}")
    
    async def upload_file(self, file_key: str, file_content: bytes, content_type: str = 'application/octet-stream') -> bool:
        """Upload file to storage"""
        try:
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=file_key,
                Body=file_content,
                ContentType=content_type
            )
            logger.info(f"File uploaded successfully: {file_key}")
            return True
        except ClientError as e:
            logger.error(f"Failed to upload file {file_key}: {e}")
            return False
    
    async def download_file(self, file_key: str) -> Optional[bytes]:
        """Download file from storage"""
        try:
            response = self.s3_client.get_object(
                Bucket=self.bucket_name,
                Key=file_key
            )
            file_content = response['Body'].read()
            logger.info(f"File downloaded successfully: {file_key}")
            return file_content
        except ClientError as e:
            logger.error(f"Failed to download file {file_key}: {e}")
            return None
    
    async def delete_file(self, file_key: str) -> bool:
        """Delete file from storage"""
        try:
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=file_key
            )
            logger.info(f"File deleted successfully: {file_key}")
            return True
        except ClientError as e:
            logger.error(f"Failed to delete file {file_key}: {e}")
            return False
    
    def get_signed_url(self, file_key: str, operation: str = 'get_object', expires_in: int = 3600) -> Optional[str]:
        """Generate signed URL for file access"""
        try:
            url = self.s3_client.generate_presigned_url(
                operation,
                Params={'Bucket': self.bucket_name, 'Key': file_key},
                ExpiresIn=expires_in
            )
            logger.info(f"Signed URL generated for {file_key}")
            return url
        except ClientError as e:
            logger.error(f"Failed to generate signed URL for {file_key}: {e}")
            return None
    
    def list_files(self, prefix: str = '', max_keys: int = 1000) -> list:
        """List files in storage with given prefix"""
        try:
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=prefix,
                MaxKeys=max_keys
            )
            
            files = []
            if 'Contents' in response:
                for obj in response['Contents']:
                    files.append({
                        'key': obj['Key'],
                        'size': obj['Size'],
                        'last_modified': obj['LastModified']
                    })
            
            logger.info(f"Listed {len(files)} files with prefix: {prefix}")
            return files
        except ClientError as e:
            logger.error(f"Failed to list files with prefix {prefix}: {e}")
            return []
    
    def file_exists(self, file_key: str) -> bool:
        """Check if file exists in storage"""
        try:
            self.s3_client.head_object(
                Bucket=self.bucket_name,
                Key=file_key
            )
            return True
        except ClientError:
            return False

# Global storage client instance
_storage_client: Optional[StorageClient] = None

def get_storage_client() -> StorageClient:
    """Get or create storage client"""
    global _storage_client
    
    if _storage_client is None:
        _storage_client = StorageClient()
    
    return _storage_client
