"""
Utility functions for the ingestion service.
"""

import hashlib
import json
import re
from datetime import datetime
from typing import Dict, Any, Union
from app.models import Event
from app.settings import settings


def generate_fingerprint(event: Event) -> str:
    """
    Generate a fingerprint for event deduplication.
    
    The fingerprint is based on tenant_id, event_type, identity, and timestamp
    to detect duplicate events within the deduplication window.
    """
    # Create a deterministic string from key event fields
    fingerprint_data = {
        "tenant_id": event.tenant_id,
        "event_type": event.event_type,
        "identity": event.identity,
        "timestamp": event.timestamp.isoformat()
    }
    
    # Convert to JSON string and hash
    fingerprint_string = json.dumps(fingerprint_data, sort_keys=True)
    fingerprint_hash = hashlib.sha256(fingerprint_string.encode()).hexdigest()
    
    return fingerprint_hash


def mask_pii_fields(event: Event) -> Event:
    """
    Apply PII masking to sensitive fields in the event.
    
    This function masks sensitive information like emails, phone numbers,
    and other PII data while preserving the structure for analytics.
    """
    masked_event = event.copy()
    
    # Mask PII in identity fields
    if masked_event.identity:
        masked_identity = {}
        for key, value in masked_event.identity.items():
            if key.lower() in settings.pii_fields:
                masked_identity[key] = mask_value(value, key)
            else:
                masked_identity[key] = value
        masked_event.identity = masked_identity
    
    # Mask PII in properties fields
    if masked_event.properties:
        masked_properties = {}
        for key, value in masked_event.properties.items():
            if key.lower() in settings.pii_fields:
                masked_properties[key] = mask_value(value, key)
            else:
                masked_properties[key] = value
        masked_event.properties = masked_properties
    
    return masked_event


def mask_value(value: Union[str, int, float, bool], field_name: str) -> str:
    """
    Mask a single value based on its field name and type.
    
    Args:
        value: The value to mask
        field_name: The name of the field (for context)
        
    Returns:
        Masked value as string
    """
    if not isinstance(value, str):
        value = str(value)
    
    field_lower = field_name.lower()
    
    # Email masking
    if field_lower == "email" and "@" in value:
        return mask_email(value)
    
    # Phone number masking
    elif field_lower in ["phone", "phone_number", "mobile"]:
        return mask_phone(value)
    
    # Credit card masking
    elif field_lower in ["credit_card", "card_number", "cc_number"]:
        return mask_credit_card(value)
    
    # SSN masking
    elif field_lower in ["ssn", "social_security"]:
        return mask_ssn(value)
    
    # Generic masking for other PII fields
    else:
        return mask_generic(value)


def mask_email(email: str) -> str:
    """Mask email address while preserving domain for analytics."""
    if "@" not in email:
        return "***@***"
    
    local_part, domain = email.split("@", 1)
    
    # Mask local part but keep first and last character
    if len(local_part) <= 2:
        masked_local = "*" * len(local_part)
    else:
        masked_local = local_part[0] + "*" * (len(local_part) - 2) + local_part[-1]
    
    return f"{masked_local}@{domain}"


def mask_phone(phone: str) -> str:
    """Mask phone number while preserving country code."""
    # Remove all non-digits
    digits = re.sub(r'\D', '', phone)
    
    if len(digits) >= 10:
        # Keep country code if present, mask the rest
        if len(digits) > 10:
            country_code = digits[:-10]
            masked_number = "*" * 6 + digits[-4:]
            return f"+{country_code}-***-***-{digits[-4:]}"
        else:
            return f"***-***-{digits[-4:]}"
    else:
        return "*" * len(phone)


def mask_credit_card(card_number: str) -> str:
    """Mask credit card number."""
    # Remove all non-digits
    digits = re.sub(r'\D', '', card_number)
    
    if len(digits) >= 4:
        return "*" * (len(digits) - 4) + digits[-4:]
    else:
        return "*" * len(digits)


def mask_ssn(ssn: str) -> str:
    """Mask Social Security Number."""
    # Remove all non-digits
    digits = re.sub(r'\D', '', ssn)
    
    if len(digits) == 9:
        return f"***-**-{digits[-4:]}"
    else:
        return "*" * len(ssn)


def mask_generic(value: str) -> str:
    """Generic masking for unknown PII fields."""
    if len(value) <= 4:
        return "*" * len(value)
    else:
        return value[:2] + "*" * (len(value) - 4) + value[-2:]


def validate_event_structure(event_data: Dict[str, Any]) -> bool:
    """
    Validate that event data has the required structure.
    
    This is a basic validation - the main validation happens in Pydantic models.
    """
    required_fields = ["event_id", "tenant_id", "timestamp", "event_type", "identity"]
    
    for field in required_fields:
        if field not in event_data:
            return False
    
    # Check identity has required fields
    identity = event_data.get("identity", {})
    if "user_id" not in identity:
        return False
    
    return True


def sanitize_event_data(event_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Sanitize event data by removing or escaping potentially dangerous content.
    
    This helps prevent injection attacks and ensures data integrity.
    """
    sanitized = {}
    
    for key, value in event_data.items():
        if isinstance(value, str):
            # Remove null bytes and control characters
            sanitized_value = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', value)
            # Limit string length
            if len(sanitized_value) > 10000:  # 10KB limit
                sanitized_value = sanitized_value[:10000]
            sanitized[key] = sanitized_value
        elif isinstance(value, dict):
            sanitized[key] = sanitize_event_data(value)
        elif isinstance(value, list):
            sanitized[key] = [sanitize_event_data(item) if isinstance(item, dict) else item for item in value]
        else:
            sanitized[key] = value
    
    return sanitized


def format_error_response(error: str, detail: str = None, trace_id: str = None) -> Dict[str, Any]:
    """Format a standardized error response."""
    response = {
        "error": error,
        "timestamp": datetime.utcnow().isoformat()
    }
    
    if detail:
        response["detail"] = detail
    
    if trace_id:
        response["trace_id"] = trace_id
    
    return response
