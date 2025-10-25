"""
Configuration settings for the processor service.
"""

import os
from typing import List, Dict, Any
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings."""
    
    # Service configuration
    service_name: str = Field(default="processor-service", description="Service name")
    service_version: str = Field(default="0.1.0", description="Service version")
    debug: bool = Field(default=False, description="Debug mode")
    
    # Kafka configuration
    kafka_brokers: str = Field(default="localhost:9092", description="Kafka broker addresses")
    kafka_topic: str = Field(default="events", description="Kafka topic for events")
    kafka_group_id: str = Field(default="processor-group", description="Kafka consumer group ID")
    kafka_client_id: str = Field(default="processor-service", description="Kafka client ID")
    
    # ClickHouse configuration
    clickhouse_host: str = Field(default="localhost", description="ClickHouse host")
    clickhouse_port: int = Field(default=8123, description="ClickHouse port")
    clickhouse_database: str = Field(default="metrics", description="ClickHouse database")
    clickhouse_user: str = Field(default="default", description="ClickHouse user")
    clickhouse_password: str = Field(default="", description="ClickHouse password")
    clickhouse_secure: bool = Field(default=False, description="Use secure connection")
    
    # S3/MinIO configuration
    s3_endpoint: str = Field(default="http://localhost:9000", description="S3 endpoint URL")
    s3_access_key: str = Field(default="minioadmin", description="S3 access key")
    s3_secret_key: str = Field(default="minioadmin123", description="S3 secret key")
    s3_bucket: str = Field(default="cold-store", description="S3 bucket name")
    s3_region: str = Field(default="us-east-1", description="S3 region")
    s3_secure: bool = Field(default=False, description="Use secure S3 connection")
    
    # Redis configuration
    redis_url: str = Field(default="redis://localhost:6379/0", description="Redis connection URL")
    redis_password: str = Field(default="", description="Redis password")
    redis_db: int = Field(default=0, description="Redis database number")
    
    # Processing configuration
    batch_size: int = Field(default=100, description="Batch size for processing")
    batch_timeout_ms: int = Field(default=5000, description="Batch timeout in milliseconds")
    max_retries: int = Field(default=3, description="Maximum retry attempts")
    retry_delay_ms: int = Field(default=1000, description="Retry delay in milliseconds")
    
    # Deduplication configuration
    dedup_window_hours: int = Field(default=24, description="Deduplication window in hours")
    dedup_redis_ttl: int = Field(default=86400, description="Deduplication Redis TTL in seconds")
    
    # Cold storage configuration
    cold_storage_enabled: bool = Field(default=True, description="Enable cold storage")
    cold_storage_delay_hours: int = Field(default=24, description="Delay before moving to cold storage")
    parquet_compression: str = Field(default="snappy", description="Parquet compression type")
    
    # Observability
    enable_metrics: bool = Field(default=True, description="Enable metrics collection")
    enable_tracing: bool = Field(default=True, description="Enable distributed tracing")
    metrics_port: int = Field(default=9091, description="Metrics server port")
    
    # Logging
    log_level: str = Field(default="INFO", description="Log level")
    log_format: str = Field(default="json", description="Log format (json/text)")
    
    # PII masking configuration
    pii_fields: List[str] = Field(
        default=["email", "phone", "ssn", "credit_card", "address"],
        description="Fields to mask for PII protection"
    )
    
    # Event processing rules
    event_type_mapping: Dict[str, str] = Field(
        default={
            "user_signup": "user_signup",
            "user_active": "user_active", 
            "payment_completed": "payment_completed",
            "onboarding_completed": "onboarding_completed"
        },
        description="Event type mapping for normalization"
    )
    
    # Materialized view refresh settings
    mv_refresh_interval_minutes: int = Field(default=5, description="Materialized view refresh interval")
    mv_batch_size: int = Field(default=1000, description="Materialized view batch size")
    
    # Performance tuning
    clickhouse_insert_batch_size: int = Field(default=1000, description="ClickHouse insert batch size")
    clickhouse_insert_timeout: int = Field(default=30, description="ClickHouse insert timeout in seconds")
    
    # Error handling
    dead_letter_queue_enabled: bool = Field(default=True, description="Enable dead letter queue")
    dead_letter_queue_topic: str = Field(default="events-dlq", description="Dead letter queue topic")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


# Global settings instance
settings = Settings()
