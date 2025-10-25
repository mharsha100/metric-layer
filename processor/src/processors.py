"""
Event processor that handles deduplication, PII masking, and storage.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from src.config import Settings
from src.deduplicator import Deduplicator
from src.clickhouse_client import ClickHouseManager
from src.s3_client import S3Manager

logger = logging.getLogger(__name__)


class EventProcessor:
    """Main event processor for handling events."""
    
    def __init__(
        self,
        clickhouse_manager: ClickHouseManager,
        s3_manager: S3Manager,
        deduplicator: Deduplicator
    ):
        self.clickhouse_manager = clickhouse_manager
        self.s3_manager = s3_manager
        self.deduplicator = deduplicator
        self.settings = Settings()
        
    async def process_events_batch(self, events: List[Dict[str, Any]]) -> Dict[str, int]:
        """
        Process a batch of events.
        
        Args:
            events: List of events to process
            
        Returns:
            Dictionary with processing statistics
        """
        if not events:
            return {"processed": 0, "duplicates": 0, "errors": 0}
        
        stats = {"processed": 0, "duplicates": 0, "errors": 0}
        
        try:
            # Step 1: Deduplication
            logger.debug(f"Processing {len(events)} events for deduplication")
            non_duplicate_events = await self.deduplicator.check_batch_duplicates(events)
            duplicate_count = len(events) - len(non_duplicate_events)
            stats["duplicates"] = duplicate_count
            
            if not non_duplicate_events:
                logger.info(f"All {len(events)} events were duplicates")
                return stats
            
            # Step 2: PII Masking and Enrichment
            logger.debug(f"Processing {len(non_duplicate_events)} non-duplicate events")
            processed_events = []
            for event in non_duplicate_events:
                try:
                    processed_event = await self._process_single_event(event)
                    processed_events.append(processed_event)
                except Exception as e:
                    logger.error(f"Error processing event {event.get('event_id', 'unknown')}: {str(e)}")
                    stats["errors"] += 1
            
            if not processed_events:
                logger.warning("No events successfully processed")
                return stats
            
            # Step 3: Store in ClickHouse (Hot Store)
            logger.debug(f"Storing {len(processed_events)} events in ClickHouse")
            clickhouse_success = await self.clickhouse_manager.insert_events(processed_events)
            
            if clickhouse_success:
                stats["processed"] = len(processed_events)
                logger.info(f"Successfully processed {len(processed_events)} events")
            else:
                stats["errors"] += len(processed_events)
                logger.error("Failed to store events in ClickHouse")
            
            # Step 4: Schedule for Cold Storage (if enabled)
            if self.settings.cold_storage_enabled:
                await self._schedule_cold_storage(processed_events)
            
            return stats
            
        except Exception as e:
            logger.error(f"Error processing event batch: {str(e)}")
            stats["errors"] = len(events)
            return stats
    
    async def _process_single_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a single event with PII masking and enrichment.
        
        Args:
            event: Event data to process
            
        Returns:
            Processed event data
        """
        # Create a copy of the event
        processed_event = event.copy()
        
        # Add processing metadata
        processed_event["processed_at"] = datetime.now(timezone.utc).isoformat()
        
        # Apply PII masking
        processed_event = self._apply_pii_masking(processed_event)
        
        # Normalize event type
        processed_event["event_type"] = self._normalize_event_type(
            processed_event.get("event_type", "")
        )
        
        # Add enrichment data
        processed_event = self._add_enrichment_data(processed_event)
        
        return processed_event
    
    def _apply_pii_masking(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Apply PII masking to sensitive fields.
        
        Args:
            event: Event data
            
        Returns:
            Event data with PII masked
        """
        # Mask PII in identity fields
        if "identity" in event and isinstance(event["identity"], dict):
            masked_identity = {}
            for key, value in event["identity"].items():
                if key.lower() in self.settings.pii_fields:
                    masked_identity[key] = self._mask_value(value, key)
                else:
                    masked_identity[key] = value
            event["identity"] = masked_identity
        
        # Mask PII in properties fields
        if "properties" in event and isinstance(event["properties"], dict):
            masked_properties = {}
            for key, value in event["properties"].items():
                if key.lower() in self.settings.pii_fields:
                    masked_properties[key] = self._mask_value(value, key)
                else:
                    masked_properties[key] = value
            event["properties"] = masked_properties
        
        return event
    
    def _mask_value(self, value: Any, field_name: str) -> str:
        """
        Mask a single value based on its field name.
        
        Args:
            value: The value to mask
            field_name: The name of the field
            
        Returns:
            Masked value as string
        """
        if not isinstance(value, str):
            value = str(value)
        
        field_lower = field_name.lower()
        
        # Email masking
        if field_lower == "email" and "@" in value:
            return self._mask_email(value)
        
        # Phone number masking
        elif field_lower in ["phone", "phone_number", "mobile"]:
            return self._mask_phone(value)
        
        # Generic masking for other PII fields
        else:
            return self._mask_generic(value)
    
    def _mask_email(self, email: str) -> str:
        """Mask email address while preserving domain."""
        if "@" not in email:
            return "***@***"
        
        local_part, domain = email.split("@", 1)
        
        if len(local_part) <= 2:
            masked_local = "*" * len(local_part)
        else:
            masked_local = local_part[0] + "*" * (len(local_part) - 2) + local_part[-1]
        
        return f"{masked_local}@{domain}"
    
    def _mask_phone(self, phone: str) -> str:
        """Mask phone number while preserving country code."""
        import re
        
        # Remove all non-digits
        digits = re.sub(r'\D', '', phone)
        
        if len(digits) >= 10:
            if len(digits) > 10:
                country_code = digits[:-10]
                masked_number = "*" * 6 + digits[-4:]
                return f"+{country_code}-***-***-{digits[-4:]}"
            else:
                return f"***-***-{digits[-4:]}"
        else:
            return "*" * len(phone)
    
    def _mask_generic(self, value: str) -> str:
        """Generic masking for unknown PII fields."""
        if len(value) <= 4:
            return "*" * len(value)
        else:
            return value[:2] + "*" * (len(value) - 4) + value[-2:]
    
    def _normalize_event_type(self, event_type: str) -> str:
        """
        Normalize event type using mapping.
        
        Args:
            event_type: Original event type
            
        Returns:
            Normalized event type
        """
        return self.settings.event_type_mapping.get(event_type, event_type)
    
    def _add_enrichment_data(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Add enrichment data to the event.
        
        Args:
            event: Event data
            
        Returns:
            Event data with enrichment
        """
        # Add time-based enrichment
        timestamp = event.get("timestamp")
        if timestamp:
            try:
                dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                event["hour"] = dt.hour
                event["day_of_week"] = dt.weekday()
                event["is_weekend"] = dt.weekday() >= 5
            except Exception as e:
                logger.warning(f"Error parsing timestamp for enrichment: {str(e)}")
        
        # Add tenant-specific enrichment
        tenant_id = event.get("tenant_id")
        if tenant_id:
            event["tenant_tier"] = self._get_tenant_tier(tenant_id)
        
        return event
    
    def _get_tenant_tier(self, tenant_id: str) -> str:
        """
        Get tenant tier based on tenant ID.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            Tenant tier
        """
        # Simple mapping for MVP - in production this would query a service
        if tenant_id.endswith("-A"):
            return "premium"
        elif tenant_id.endswith("-B"):
            return "standard"
        else:
            return "basic"
    
    async def _schedule_cold_storage(self, events: List[Dict[str, Any]]):
        """
        Schedule events for cold storage.
        
        Args:
            events: Events to schedule for cold storage
        """
        try:
            # Group events by tenant and date
            events_by_tenant_date = {}
            
            for event in events:
                tenant_id = event.get("tenant_id")
                timestamp = event.get("timestamp")
                
                if tenant_id and timestamp:
                    try:
                        dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                        date_str = dt.strftime('%Y-%m-%d')
                        
                        key = f"{tenant_id}:{date_str}"
                        if key not in events_by_tenant_date:
                            events_by_tenant_date[key] = []
                        
                        events_by_tenant_date[key].append(event)
                        
                    except Exception as e:
                        logger.warning(f"Error parsing timestamp for cold storage: {str(e)}")
            
            # Store each group in S3
            for key, tenant_events in events_by_tenant_date.items():
                tenant_id, date_str = key.split(":", 1)
                await self.s3_manager.store_events_parquet(tenant_events, tenant_id, date_str)
            
            logger.info(f"Scheduled {len(events)} events for cold storage")
            
        except Exception as e:
            logger.error(f"Error scheduling cold storage: {str(e)}")
    
    async def get_processing_stats(self) -> Dict[str, Any]:
        """Get processing statistics."""
        try:
            clickhouse_stats = await self.clickhouse_manager.get_table_stats()
            s3_stats = await self.s3_manager.get_storage_stats()
            dedup_stats = await self.deduplicator.get_stats()
            
            return {
                "clickhouse": clickhouse_stats,
                "s3": s3_stats,
                "deduplication": dedup_stats,
                "pii_fields": self.settings.pii_fields,
                "cold_storage_enabled": self.settings.cold_storage_enabled
            }
            
        except Exception as e:
            logger.error(f"Error getting processing stats: {str(e)}")
            return {"error": str(e)}
