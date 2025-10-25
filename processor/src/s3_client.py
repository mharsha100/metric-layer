"""
S3 client for cold storage of events.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
import boto3
from botocore.exceptions import ClientError, NoCredentialsError
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from io import BytesIO

from src.config import Settings

logger = logging.getLogger(__name__)


class S3Manager:
    """S3/MinIO manager for cold storage."""
    
    def __init__(self, settings: Settings):
        self.settings = settings
        self.s3_client: Optional[boto3.client] = None
        self._connected = False
        
    async def connect(self):
        """Connect to S3/MinIO."""
        try:
            # Create S3 client
            self.s3_client = boto3.client(
                's3',
                endpoint_url=self.settings.s3_endpoint,
                aws_access_key_id=self.settings.s3_access_key,
                aws_secret_access_key=self.settings.s3_secret_key,
                region_name=self.settings.s3_region,
                use_ssl=self.settings.s3_secure
            )
            
            # Test connection by listing buckets
            response = self.s3_client.list_buckets()
            self._connected = True
            
            logger.info("Connected to S3/MinIO")
            
            # Ensure bucket exists
            await self._ensure_bucket_exists()
            
        except NoCredentialsError:
            logger.error("S3 credentials not found")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to S3/MinIO: {str(e)}")
            raise
    
    async def close(self):
        """Close S3 connection."""
        if self.s3_client:
            self.s3_client = None
            self._connected = False
            logger.info("S3 connection closed")
    
    def is_connected(self) -> bool:
        """Check if S3 is connected."""
        return self._connected
    
    async def _ensure_bucket_exists(self):
        """Ensure the cold storage bucket exists."""
        try:
            self.s3_client.head_bucket(Bucket=self.settings.s3_bucket)
            logger.info(f"Bucket {self.settings.s3_bucket} exists")
        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == '404':
                # Bucket doesn't exist, create it
                self.s3_client.create_bucket(Bucket=self.settings.s3_bucket)
                logger.info(f"Created bucket {self.settings.s3_bucket}")
            else:
                logger.error(f"Error checking bucket: {str(e)}")
                raise
    
    async def store_events_parquet(self, events: List[Dict[str, Any]], tenant_id: str, date: str) -> bool:
        """
        Store events as Parquet file in S3.
        
        Args:
            events: List of events to store
            tenant_id: Tenant identifier
            date: Date in YYYY-MM-DD format
            
        Returns:
            True if successful, False otherwise
        """
        if not self._connected or not self.s3_client:
            logger.error("S3 not connected")
            return False
        
        if not events:
            return True
        
        try:
            # Convert events to DataFrame
            df = pd.DataFrame(events)
            
            # Convert DataFrame to Parquet
            parquet_buffer = BytesIO()
            
            # Write to Parquet with compression
            df.to_parquet(
                parquet_buffer,
                engine='pyarrow',
                compression=self.settings.parquet_compression,
                index=False
            )
            
            parquet_buffer.seek(0)
            
            # Generate S3 key with tenant/year/month/day structure
            year, month, day = date.split('-')
            s3_key = f"tenant={tenant_id}/year={year}/month={month}/day={day}/events.parquet"
            
            # Upload to S3
            self.s3_client.put_object(
                Bucket=self.settings.s3_bucket,
                Key=s3_key,
                Body=parquet_buffer.getvalue(),
                ContentType='application/octet-stream'
            )
            
            logger.info(f"Stored {len(events)} events to S3: {s3_key}")
            return True
            
        except Exception as e:
            logger.error(f"Error storing events to S3: {str(e)}")
            return False
    
    async def get_events_from_s3(self, tenant_id: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """
        Retrieve events from S3 for a date range.
        
        Args:
            tenant_id: Tenant identifier
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            
        Returns:
            List of events
        """
        if not self._connected or not self.s3_client:
            logger.error("S3 not connected")
            return []
        
        try:
            events = []
            
            # Generate date range
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_dt = datetime.strptime(end_date, '%Y-%m-%d')
            
            current_dt = start_dt
            while current_dt <= end_dt:
                date_str = current_dt.strftime('%Y-%m-%d')
                year, month, day = date_str.split('-')
                
                # Generate S3 key pattern
                s3_prefix = f"tenant={tenant_id}/year={year}/month={month}/day={day}/"
                
                # List objects with this prefix
                response = self.s3_client.list_objects_v2(
                    Bucket=self.settings.s3_bucket,
                    Prefix=s3_prefix
                )
                
                # Download and process each Parquet file
                for obj in response.get('Contents', []):
                    s3_key = obj['Key']
                    
                    # Download object
                    response = self.s3_client.get_object(
                        Bucket=self.settings.s3_bucket,
                        Key=s3_key
                    )
                    
                    # Read Parquet data
                    parquet_data = BytesIO(response['Body'].read())
                    df = pd.read_parquet(parquet_data)
                    
                    # Convert to list of dictionaries
                    day_events = df.to_dict('records')
                    events.extend(day_events)
                
                current_dt += timedelta(days=1)
            
            logger.info(f"Retrieved {len(events)} events from S3 for tenant {tenant_id}")
            return events
            
        except Exception as e:
            logger.error(f"Error retrieving events from S3: {str(e)}")
            return []
    
    async def archive_old_events(self, tenant_id: str, cutoff_date: str) -> int:
        """
        Archive events older than cutoff date to S3.
        
        Args:
            tenant_id: Tenant identifier
            cutoff_date: Cutoff date in YYYY-MM-DD format
            
        Returns:
            Number of events archived
        """
        if not self._connected or not self.s3_client:
            logger.error("S3 not connected")
            return 0
        
        try:
            # This would typically be called from ClickHouse to get old events
            # For now, we'll implement a placeholder
            logger.info(f"Archiving events for tenant {tenant_id} before {cutoff_date}")
            
            # In a real implementation, this would:
            # 1. Query ClickHouse for events older than cutoff_date
            # 2. Group events by date
            # 3. Store each day's events as Parquet in S3
            # 4. Delete old events from ClickHouse
            
            return 0
            
        except Exception as e:
            logger.error(f"Error archiving events: {str(e)}")
            return 0
    
    async def get_storage_stats(self) -> Dict[str, Any]:
        """Get S3 storage statistics."""
        if not self._connected or not self.s3_client:
            return {"connected": False}
        
        try:
            # Get bucket size and object count
            response = self.s3_client.list_objects_v2(
                Bucket=self.settings.s3_bucket
            )
            
            total_size = 0
            object_count = 0
            
            for obj in response.get('Contents', []):
                total_size += obj['Size']
                object_count += 1
            
            return {
                "connected": True,
                "bucket": self.settings.s3_bucket,
                "total_objects": object_count,
                "total_size_bytes": total_size,
                "total_size_mb": round(total_size / (1024 * 1024), 2)
            }
            
        except Exception as e:
            logger.error(f"Error getting storage stats: {str(e)}")
            return {"connected": True, "error": str(e)}
    
    async def cleanup_old_files(self, days_to_keep: int = 365):
        """Clean up files older than specified days."""
        if not self._connected or not self.s3_client:
            logger.error("S3 not connected")
            return
        
        try:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_to_keep)
            
            # List all objects
            response = self.s3_client.list_objects_v2(
                Bucket=self.settings.s3_bucket
            )
            
            deleted_count = 0
            for obj in response.get('Contents', []):
                if obj['LastModified'].replace(tzinfo=timezone.utc) < cutoff_date:
                    self.s3_client.delete_object(
                        Bucket=self.settings.s3_bucket,
                        Key=obj['Key']
                    )
                    deleted_count += 1
            
            logger.info(f"Cleaned up {deleted_count} old files from S3")
            
        except Exception as e:
            logger.error(f"Error cleaning up old files: {str(e)}")
