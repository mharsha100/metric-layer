"""
Kafka producer for streaming events to the processing pipeline.
"""

import asyncio
import json
import logging
from typing import Dict, Any, Optional
from aiokafka import AIOKafkaProducer
from aiokafka.errors import KafkaError

logger = logging.getLogger(__name__)


class KafkaProducer:
    """Async Kafka producer for event streaming."""
    
    def __init__(self, brokers: str, topic: str):
        self.brokers = brokers.split(',')
        self.topic = topic
        self.producer: Optional[AIOKafkaProducer] = None
        self._running = False
    
    async def start(self):
        """Start the Kafka producer."""
        try:
            self.producer = AIOKafkaProducer(
                bootstrap_servers=self.brokers,
                value_serializer=lambda v: json.dumps(v).encode('utf-8'),
                key_serializer=lambda k: k.encode('utf-8') if k else None,
                acks='all',  # Wait for all replicas to acknowledge
                retries=3,
                retry_backoff_ms=100,
                request_timeout_ms=30000,
                max_block_ms=10000
            )
            
            await self.producer.start()
            self._running = True
            
            logger.info(f"Kafka producer started for topic: {self.topic}")
            
        except Exception as e:
            logger.error(f"Failed to start Kafka producer: {str(e)}")
            raise
    
    async def stop(self):
        """Stop the Kafka producer."""
        if self.producer and self._running:
            try:
                await self.producer.stop()
                self._running = False
                logger.info("Kafka producer stopped")
            except Exception as e:
                logger.error(f"Error stopping Kafka producer: {str(e)}")
    
    async def send_event(self, event: Dict[str, Any]) -> bool:
        """
        Send a single event to Kafka.
        
        Args:
            event: Event data to send
            
        Returns:
            bool: True if successful, False otherwise
        """
        if not self._running or not self.producer:
            logger.error("Kafka producer not running")
            return False
        
        try:
            # Use tenant_id as partition key for consistent partitioning
            partition_key = event.get('tenant_id', 'default')
            
            # Send the event
            await self.producer.send_and_wait(
                self.topic,
                value=event,
                key=partition_key
            )
            
            logger.debug(f"Event sent to Kafka: {event.get('event_id', 'unknown')}")
            return True
            
        except KafkaError as e:
            logger.error(f"Kafka error sending event: {str(e)}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error sending event: {str(e)}")
            return False
    
    async def send_events_batch(self, events: list[Dict[str, Any]]) -> Dict[str, int]:
        """
        Send multiple events in a batch.
        
        Args:
            events: List of event data to send
            
        Returns:
            Dict with 'sent' and 'failed' counts
        """
        if not self._running or not self.producer:
            logger.error("Kafka producer not running")
            return {"sent": 0, "failed": len(events)}
        
        results = {"sent": 0, "failed": 0}
        
        # Send events in parallel
        tasks = []
        for event in events:
            task = self._send_single_event(event)
            tasks.append(task)
        
        # Wait for all sends to complete
        send_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Count results
        for result in send_results:
            if isinstance(result, Exception):
                results["failed"] += 1
            elif result:
                results["sent"] += 1
            else:
                results["failed"] += 1
        
        logger.info(f"Batch send complete: {results['sent']} sent, {results['failed']} failed")
        return results
    
    async def _send_single_event(self, event: Dict[str, Any]) -> bool:
        """Helper method to send a single event."""
        try:
            partition_key = event.get('tenant_id', 'default')
            
            await self.producer.send_and_wait(
                self.topic,
                value=event,
                key=partition_key
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Error sending event {event.get('event_id', 'unknown')}: {str(e)}")
            return False
    
    async def health_check(self) -> bool:
        """Check if the producer is healthy."""
        try:
            if not self._running or not self.producer:
                return False
            
            # Try to get metadata to verify connection
            metadata = await self.producer.client.cluster()
            return metadata is not None
            
        except Exception as e:
            logger.error(f"Health check failed: {str(e)}")
            return False
    
    def get_stats(self) -> Dict[str, Any]:
        """Get producer statistics."""
        return {
            "running": self._running,
            "brokers": self.brokers,
            "topic": self.topic,
            "producer": self.producer is not None
        }
