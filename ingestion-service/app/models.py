"""
Pydantic models for event validation and API responses.
"""

from datetime import datetime
from typing import Dict, Any, Optional, Union
from pydantic import BaseModel, Field, validator, EmailStr
import re


class Event(BaseModel):
    """Canonical event envelope for analytics data."""
    
    event_id: str = Field(..., description="Unique event identifier (UUID v4)")
    tenant_id: str = Field(..., description="Tenant identifier", min_length=1, max_length=100)
    timestamp: datetime = Field(..., description="Event timestamp in ISO 8601 format")
    event_type: str = Field(..., description="Type of event", min_length=1, max_length=50)
    identity: Dict[str, str] = Field(..., description="User identity information")
    properties: Dict[str, Union[str, int, float, bool]] = Field(
        default_factory=dict, 
        description="Event-specific properties"
    )
    
    @validator('event_id')
    def validate_event_id(cls, v):
        """Validate event_id is a valid UUID v4."""
        uuid_pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$'
        if not re.match(uuid_pattern, v, re.IGNORECASE):
            raise ValueError('event_id must be a valid UUID v4')
        return v
    
    @validator('tenant_id')
    def validate_tenant_id(cls, v):
        """Validate tenant_id format."""
        if not re.match(r'^[a-zA-Z0-9_-]+$', v):
            raise ValueError('tenant_id must contain only alphanumeric characters, underscores, and hyphens')
        return v
    
    @validator('event_type')
    def validate_event_type(cls, v):
        """Validate event_type format."""
        if not re.match(r'^[a-zA-Z0-9_]+$', v):
            raise ValueError('event_type must contain only alphanumeric characters and underscores')
        return v
    
    @validator('identity')
    def validate_identity(cls, v):
        """Validate identity fields."""
        required_fields = ['user_id']
        for field in required_fields:
            if field not in v:
                raise ValueError(f'identity must contain {field}')
        
        # Validate email if present
        if 'email' in v:
            email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
            if not re.match(email_pattern, v['email']):
                raise ValueError('email must be a valid email address')
        
        return v
    
    @validator('timestamp')
    def validate_timestamp(cls, v):
        """Validate timestamp is not too far in the past or future."""
        now = datetime.utcnow()
        max_past = now.replace(year=now.year - 1)  # 1 year ago
        max_future = now.replace(year=now.year + 1)  # 1 year in future
        
        if v < max_past:
            raise ValueError('timestamp cannot be more than 1 year in the past')
        if v > max_future:
            raise ValueError('timestamp cannot be more than 1 year in the future')
        
        return v


class EventResponse(BaseModel):
    """Response model for event ingestion."""
    
    event_id: str = Field(..., description="Event identifier")
    status: str = Field(..., description="Processing status")
    timestamp: str = Field(..., description="Response timestamp")
    trace_id: str = Field(..., description="Trace identifier for debugging")


class HealthResponse(BaseModel):
    """Health check response model."""
    
    status: str = Field(..., description="Service health status")
    timestamp: str = Field(..., description="Health check timestamp")
    service: str = Field(..., description="Service name")
    version: str = Field(..., description="Service version")


class BatchEventResponse(BaseModel):
    """Response model for batch event ingestion."""
    
    processed: int = Field(..., description="Number of successfully processed events")
    failed: int = Field(..., description="Number of failed events")
    results: Dict[str, Any] = Field(..., description="Detailed results")
    trace_id: str = Field(..., description="Trace identifier")


class ErrorResponse(BaseModel):
    """Error response model."""
    
    error: str = Field(..., description="Error message")
    detail: Optional[str] = Field(None, description="Additional error details")
    trace_id: Optional[str] = Field(None, description="Trace identifier")
    timestamp: str = Field(..., description="Error timestamp")


class TenantInfo(BaseModel):
    """Tenant information model."""
    
    tenant_id: str = Field(..., description="Tenant identifier")
    name: str = Field(..., description="Tenant name")
    status: str = Field(..., description="Tenant status")
    created_at: datetime = Field(..., description="Tenant creation timestamp")
    api_keys: list[str] = Field(default_factory=list, description="Active API keys")


class APIKeyInfo(BaseModel):
    """API key information model."""
    
    key_id: str = Field(..., description="API key identifier")
    tenant_id: str = Field(..., description="Associated tenant ID")
    name: str = Field(..., description="API key name")
    permissions: list[str] = Field(default_factory=list, description="Key permissions")
    created_at: datetime = Field(..., description="Key creation timestamp")
    expires_at: Optional[datetime] = Field(None, description="Key expiration timestamp")
    last_used: Optional[datetime] = Field(None, description="Last usage timestamp")
