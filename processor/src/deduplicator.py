"""
Event deduplication module using Redis for fingerprint storage.
"""

import asyncio
import hashlib
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, Set
import redis.asyncio as redis

from src.config import Settings

logger = logging.getLogger(__name__)


class Deduplicator:
    """Event deduplication service using Redis."""
    
    def __init__(self, settings: Settings):
        self.settings = settings
        self.redis_client: Optional[redis.Redis] = None
        self._connected = False
        
    async def connect(self):
        """Connect to Redis."""
        try:
            self.redis_client = redis.from_url(
                self.settings.redis_url,
                password=self.settings.redis_password,
                db=self.settings.redis_db,
                decode_responses=True
            )
            
            # Test connection
            await self.redis_client.ping()
            self._connected = True
            
            logger.info("Connected to Redis for deduplication")
            
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {str(e)}")
            raise
    
    async def close(self):
        """Close Redis connection."""
        if self.redis_client:
            await self.redis_client.close()
            self._connected = False
            logger.info("Redis connection closed")
    
    def generate_fingerprint(self, event: Dict[str, Any]) -> str:
        """
        Generate a fingerprint for event deduplication.
        
        The fingerprint is based on tenant_id, event_type, identity, and timestamp
        to detect duplicate events within the deduplication window.
        """
        # Create a deterministic string from key event fields
        fingerprint_data = {
            "tenant_id": event.get("tenant_id"),
            "event_type": event.get("event_type"),
            "identity": event.get("identity", {}),
            "timestamp": event.get("timestamp")
        }
        
        # Convert to JSON string and hash
        fingerprint_string = json.dumps(fingerprint_data, sort_keys=True)
        fingerprint_hash = hashlib.sha256(fingerprint_string.encode()).hexdigest()
        
        return fingerprint_hash
    
    async def is_duplicate(self, event: Dict[str, Any]) -> bool:
        """
        Check if an event is a duplicate.
        
        Args:
            event: Event data to check
            
        Returns:
            True if event is a duplicate, False otherwise
        """
        if not self._connected:
            logger.warning("Redis not connected, skipping deduplication")
            return False
        
        try:
            fingerprint = self.generate_fingerprint(event)
            
            # Check if fingerprint exists in Redis
            exists = await self.redis_client.exists(f"dedup:{fingerprint}")
            
            if exists:
                logger.debug(f"Duplicate event detected: {fingerprint[:16]}...")
                return True
            
            # Store fingerprint with TTL
            await self.redis_client.setex(
                f"dedup:{fingerprint}",
                self.settings.dedup_redis_ttl,
                json.dumps({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event_id": event.get("event_id"),
                    "tenant_id": event.get("tenant_id")
                })
            )
            
            return False
            
        except Exception as e:
            logger.error(f"Error checking duplicate: {str(e)}")
            # Default to not duplicate on error
            return False
    
    async def check_batch_duplicates(self, events: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
        """
        Check a batch of events for duplicates and return non-duplicate events.
        
        Args:
            events: List of events to check
            
        Returns:
            List of non-duplicate events
        """
        if not self._connected:
            logger.warning("Redis not connected, skipping deduplication")
            return events
        
        non_duplicates = []
        duplicate_count = 0
        
        try:
            # Generate fingerprints for all events
            fingerprints = []
            for event in events:
                fingerprint = self.generate_fingerprint(event)
                fingerprints.append((fingerprint, event))
            
            # Check all fingerprints at once
            fingerprint_keys = [f"dedup:{fp}" for fp, _ in fingerprints]
            exists_results = await self.redis_client.mget(fingerprint_keys)
            
            # Process results
            pipeline = self.redis_client.pipeline()
            for i, (fingerprint, event) in enumerate(fingerprints):
                if exists_results[i] is None:
                    # Not a duplicate, store fingerprint
                    pipeline.setex(
                        f"dedup:{fingerprint}",
                        self.settings.dedup_redis_ttl,
                        json.dumps({
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "event_id": event.get("event_id"),
                            "tenant_id": event.get("tenant_id")
                        })
                    )
                    non_duplicates.append(event)
                else:
                    duplicate_count += 1
            
            # Execute pipeline
            await pipeline.execute()
            
            logger.info(f"Processed {len(events)} events: {len(non_duplicates)} new, {duplicate_count} duplicates")
            
        except Exception as e:
            logger.error(f"Error checking batch duplicates: {str(e)}")
            # Return all events on error
            return events
        
        return non_duplicates
    
    async def cleanup_expired_fingerprints(self):
        """Clean up expired fingerprints (Redis TTL handles this automatically)."""
        # Redis TTL automatically handles cleanup, but we can add manual cleanup if needed
        try:
            if self._connected:
                # Get all dedup keys
                keys = await self.redis_client.keys("dedup:*")
                logger.info(f"Current deduplication fingerprints: {len(keys)}")
        except Exception as e:
            logger.error(f"Error during cleanup: {str(e)}")
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get deduplication statistics."""
        try:
            if not self._connected:
                return {"connected": False}
            
            # Get all dedup keys
            keys = await self.redis_client.keys("dedup:*")
            
            return {
                "connected": True,
                "total_fingerprints": len(keys),
                "ttl_seconds": self.settings.dedup_redis_ttl,
                "window_hours": self.settings.dedup_window_hours
            }
            
        except Exception as e:
            logger.error(f"Error getting stats: {str(e)}")
            return {"connected": False, "error": str(e)}
    
    def is_connected(self) -> bool:
        """Check if Redis is connected."""
        return self._connected
