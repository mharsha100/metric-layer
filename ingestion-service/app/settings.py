"""
Configuration settings for the ingestion service.
"""

import os
from typing import Dict, List
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings."""
    
    # Service configuration
    service_name: str = Field(default="ingestion-service", description="Service name")
    service_version: str = Field(default="0.1.0", description="Service version")
    debug: bool = Field(default=False, description="Debug mode")
    
    # API configuration
    api_title: str = Field(default="Cognifyve Metric Layer - Ingestion Service", description="API title")
    api_version: str = Field(default="0.1.0", description="API version")
    api_description: str = Field(default="Event ingestion API for analytics pipeline", description="API description")
    
    # Server configuration
    host: str = Field(default="0.0.0.0", description="Server host")
    port: int = Field(default=8000, description="Server port")
    workers: int = Field(default=1, description="Number of worker processes")
    
    # Kafka configuration
    kafka_brokers: str = Field(default="localhost:9092", description="Kafka broker addresses")
    kafka_topic: str = Field(default="events", description="Kafka topic for events")
    kafka_client_id: str = Field(default="ingestion-service", description="Kafka client ID")
    
    # Redis configuration
    redis_url: str = Field(default="redis://localhost:6379/0", description="Redis connection URL")
    redis_password: str = Field(default="", description="Redis password")
    redis_db: int = Field(default=0, description="Redis database number")
    
    # ClickHouse configuration
    clickhouse_host: str = Field(default="localhost", description="ClickHouse host")
    clickhouse_port: int = Field(default=8123, description="ClickHouse port")
    clickhouse_database: str = Field(default="metrics", description="ClickHouse database")
    clickhouse_user: str = Field(default="default", description="ClickHouse user")
    clickhouse_password: str = Field(default="", description="ClickHouse password")
    
    # Security configuration
    secret_key: str = Field(default="your-secret-key-change-in-production", description="Secret key for JWT")
    algorithm: str = Field(default="HS256", description="JWT algorithm")
    access_token_expire_minutes: int = Field(default=30, description="Access token expiration in minutes")
    
    # Rate limiting
    rate_limit_requests: int = Field(default=1000, description="Rate limit requests per minute")
    rate_limit_window: int = Field(default=60, description="Rate limit window in seconds")
    
    # Batch processing
    max_batch_size: int = Field(default=100, description="Maximum batch size for events")
    batch_timeout_ms: int = Field(default=5000, description="Batch timeout in milliseconds")
    
    # Observability
    enable_metrics: bool = Field(default=True, description="Enable metrics collection")
    enable_tracing: bool = Field(default=True, description="Enable distributed tracing")
    metrics_port: int = Field(default=9090, description="Metrics server port")
    
    # Logging
    log_level: str = Field(default="INFO", description="Log level")
    log_format: str = Field(default="json", description="Log format (json/text)")
    
    # MVP-specific settings (simplified for development)
    allowed_api_keys: List[str] = Field(
        default=[
            "ck_test_key_tenant_a_12345678901234567890",
            "ck_test_key_tenant_b_12345678901234567890", 
            "ck_test_key_tenant_c_12345678901234567890"
        ],
        description="Allowed API keys for MVP"
    )
    
    api_key_tenant_mapping: Dict[str, List[str]] = Field(
        default={
            "ck_test_key_tenant_a_12345678901234567890": ["tenant-A", "tenant-B"],
            "ck_test_key_tenant_b_12345678901234567890": ["tenant-B", "tenant-C"],
            "ck_test_key_tenant_c_12345678901234567890": ["tenant-C"]
        },
        description="API key to tenant mapping for MVP"
    )
    
    # PII masking configuration
    pii_fields: List[str] = Field(
        default=["email", "phone", "ssn", "credit_card"],
        description="Fields to mask for PII protection"
    )
    
    # Deduplication
    dedup_window_hours: int = Field(default=24, description="Deduplication window in hours")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


# Global settings instance
settings = Settings()
