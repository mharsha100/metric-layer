"""
Authentication and authorization module for the ingestion service.
"""

import logging
from datetime import datetime
from typing import Optional, Dict, Any
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import redis.asyncio as redis
import json

from app.settings import Settings

logger = logging.getLogger(__name__)
settings = Settings()

# HTTP Bearer token scheme
security = HTTPBearer()

# Redis client for API key caching
redis_client: Optional[redis.Redis] = None


async def get_redis_client() -> redis.Redis:
    """Get Redis client instance."""
    global redis_client
    if redis_client is None:
        redis_client = redis.from_url(settings.redis_url)
    return redis_client


async def get_api_key(credentials: HTTPAuthorizationCredentials = Depends(security)) -> str:
    """
    Extract and validate API key from Authorization header.
    
    Expected format: Bearer <api_key>
    """
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    api_key = credentials.credentials
    
    # Basic validation
    if len(api_key) < 10:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key format"
        )
    
    return api_key


async def verify_tenant_access(api_key: str, tenant_id: str) -> bool:
    """
    Verify that the API key has access to the specified tenant.
    
    This is a simplified implementation. In production, this would:
    1. Validate the API key against a secure store
    2. Check tenant permissions
    3. Verify rate limits
    4. Log access attempts
    """
    try:
        # For MVP, we'll use a simple validation approach
        # In production, this would query a proper auth service
        
        # Check if API key is in our allowed keys (from settings)
        allowed_keys = settings.allowed_api_keys
        
        if api_key not in allowed_keys:
            logger.warning(f"Invalid API key attempted: {api_key[:8]}...")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key"
            )
        
        # Check tenant access (simplified - in production, this would be more sophisticated)
        if not await _check_tenant_permission(api_key, tenant_id):
            logger.warning(f"API key {api_key[:8]}... denied access to tenant {tenant_id}")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied for tenant {tenant_id}"
            )
        
        # Log successful access
        logger.info(f"API key {api_key[:8]}... granted access to tenant {tenant_id}")
        
        return True
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error verifying tenant access: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication service error"
        )


async def _check_tenant_permission(api_key: str, tenant_id: str) -> bool:
    """
    Check if API key has permission to access tenant.
    
    This is a simplified implementation for MVP.
    In production, this would query a proper authorization service.
    """
    try:
        # Get Redis client
        redis_client = await get_redis_client()
        
        # Check cache first
        cache_key = f"api_key:{api_key}:tenant:{tenant_id}"
        cached_result = await redis_client.get(cache_key)
        
        if cached_result:
            result = json.loads(cached_result)
            return result.get("allowed", False)
        
        # For MVP, implement simple tenant mapping
        # In production, this would query a proper auth service
        tenant_permissions = await _get_tenant_permissions(api_key)
        
        allowed = tenant_id in tenant_permissions
        
        # Cache the result for 5 minutes
        await redis_client.setex(
            cache_key,
            300,  # 5 minutes
            json.dumps({"allowed": allowed})
        )
        
        return allowed
        
    except Exception as e:
        logger.error(f"Error checking tenant permission: {str(e)}")
        # Default to deny on error
        return False


async def _get_tenant_permissions(api_key: str) -> list[str]:
    """
    Get list of tenants that the API key can access.
    
    This is a simplified implementation for MVP.
    In production, this would query a proper authorization service.
    """
    try:
        redis_client = await get_redis_client()
        
        # Check cache first
        cache_key = f"api_key:{api_key}:tenants"
        cached_tenants = await redis_client.get(cache_key)
        
        if cached_tenants:
            return json.loads(cached_tenants)
        
        # For MVP, use simple mapping from settings
        # In production, this would query a proper auth service
        tenant_mapping = settings.api_key_tenant_mapping
        
        allowed_tenants = tenant_mapping.get(api_key, [])
        
        # Cache for 10 minutes
        await redis_client.setex(
            cache_key,
            600,  # 10 minutes
            json.dumps(allowed_tenants)
        )
        
        return allowed_tenants
        
    except Exception as e:
        logger.error(f"Error getting tenant permissions: {str(e)}")
        return []


async def log_api_access(api_key: str, tenant_id: str, event_type: str, success: bool):
    """Log API access for audit purposes."""
    try:
        redis_client = await get_redis_client()
        
        # Create audit log entry
        audit_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "api_key": api_key[:8] + "...",  # Partial key for security
            "tenant_id": tenant_id,
            "event_type": event_type,
            "success": success
        }
        
        # Store in Redis list (for audit trail)
        await redis_client.lpush(
            "audit_log",
            json.dumps(audit_entry)
        )
        
        # Keep only last 1000 entries
        await redis_client.ltrim("audit_log", 0, 999)
        
    except Exception as e:
        logger.error(f"Error logging API access: {str(e)}")


def create_api_key() -> str:
    """Generate a new API key."""
    import secrets
    import string
    
    # Generate a secure random key
    alphabet = string.ascii_letters + string.digits
    key = ''.join(secrets.choice(alphabet) for _ in range(32))
    
    return f"ck_{key}"


def validate_api_key_format(api_key: str) -> bool:
    """Validate API key format."""
    if not api_key.startswith("ck_"):
        return False
    
    if len(api_key) != 35:  # "ck_" + 32 chars
        return False
    
    # Check if remaining characters are alphanumeric
    key_part = api_key[3:]
    return key_part.isalnum()
