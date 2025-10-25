"""
Cognifyve Metric Layer - Event Processor Service

Kafka consumer service that processes events with deduplication,
PII masking, and stores them in ClickHouse hot store and S3 cold store.
"""

import asyncio
import json
import logging
import signal
import sys
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional

from aiokafka import AIOKafkaConsumer
from aiokafka.errors import KafkaError
import clickhouse_driver
from clickhouse_driver import Client as ClickHouseClient

from src.config import Settings
from src.deduplicator import Deduplicator
from src.clickhouse_client import ClickHouseManager
from src.s3_client import S3Manager
from src.processors import EventProcessor
from src.metrics import MetricsCollector

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global settings
settings = Settings()


class EventProcessorService:
    """Main event processor service."""
    
    def __init__(self):
        self.consumer: Optional[AIOKafkaConsumer] = None
        self.clickhouse_manager: Optional[ClickHouseManager] = None
        self.s3_manager: Optional[S3Manager] = None
        self.deduplicator: Optional[Deduplicator] = None
        self.event_processor: Optional[EventProcessor] = None
        self.metrics_collector: Optional[MetricsCollector] = None
        self.running = False
        
    async def start(self):
        """Start the processor service."""
        try:
            logger.info("Starting Event Processor Service...")
            
            # Initialize components
            await self._initialize_components()
            
            # Start Kafka consumer
            await self._start_kafka_consumer()
            
            self.running = True
            logger.info("Event Processor Service started successfully")
            
        except Exception as e:
            logger.error(f"Failed to start processor service: {str(e)}")
            await self.stop()
            raise
    
    async def stop(self):
        """Stop the processor service."""
        logger.info("Stopping Event Processor Service...")
        self.running = False
        
        if self.consumer:
            await self.consumer.stop()
            logger.info("Kafka consumer stopped")
        
        if self.clickhouse_manager:
            await self.clickhouse_manager.close()
            logger.info("ClickHouse connection closed")
        
        if self.s3_manager:
            await self.s3_manager.close()
            logger.info("S3 connection closed")
        
        logger.info("Event Processor Service stopped")
    
    async def _initialize_components(self):
        """Initialize all service components."""
        # Initialize ClickHouse manager
        self.clickhouse_manager = ClickHouseManager(settings)
        await self.clickhouse_manager.connect()
        
        # Initialize S3 manager
        self.s3_manager = S3Manager(settings)
        await self.s3_manager.connect()
        
        # Initialize deduplicator
        self.deduplicator = Deduplicator(settings)
        
        # Initialize event processor
        self.event_processor = EventProcessor(
            self.clickhouse_manager,
            self.s3_manager,
            self.deduplicator
        )
        
        # Initialize metrics collector
        self.metrics_collector = MetricsCollector()
        
        logger.info("All components initialized")
    
    async def _start_kafka_consumer(self):
        """Start Kafka consumer."""
        self.consumer = AIOKafkaConsumer(
            settings.kafka_topic,
            bootstrap_servers=settings.kafka_brokers.split(','),
            group_id=settings.kafka_group_id,
            auto_offset_reset='latest',
            enable_auto_commit=True,
            auto_commit_interval_ms=1000,
            max_poll_records=100,
            session_timeout_ms=30000,
            heartbeat_interval_ms=10000,
            value_deserializer=lambda m: json.loads(m.decode('utf-8'))
        )
        
        await self.consumer.start()
        logger.info(f"Kafka consumer started for topic: {settings.kafka_topic}")
    
    async def process_events(self):
        """Main event processing loop."""
        logger.info("Starting event processing loop...")
        
        try:
            while self.running:
                try:
                    # Poll for messages
                    msg_pack = await self.consumer.getmany(timeout_ms=1000)
                    
                    if not msg_pack:
                        continue
                    
                    # Process messages from all partitions
                    for topic_partition, messages in msg_pack.items():
                        await self._process_message_batch(messages)
                    
                except KafkaError as e:
                    logger.error(f"Kafka error: {str(e)}")
                    await asyncio.sleep(1)
                except Exception as e:
                    logger.error(f"Unexpected error in processing loop: {str(e)}")
                    await asyncio.sleep(1)
                    
        except asyncio.CancelledError:
            logger.info("Event processing loop cancelled")
        except Exception as e:
            logger.error(f"Fatal error in processing loop: {str(e)}")
            raise
    
    async def _process_message_batch(self, messages: List[Any]):
        """Process a batch of messages."""
        if not messages:
            return
        
        logger.debug(f"Processing batch of {len(messages)} messages")
        
        events = []
        for message in messages:
            try:
                event_data = message.value
                events.append(event_data)
            except Exception as e:
                logger.error(f"Error deserializing message: {str(e)}")
                continue
        
        if events:
            # Process events in batch
            await self.event_processor.process_events_batch(events)
            
            # Update metrics
            self.metrics_collector.record_events_processed(len(events))


async def main():
    """Main entry point."""
    service = EventProcessorService()
    
    # Set up signal handlers
    def signal_handler(signum, frame):
        logger.info(f"Received signal {signum}, shutting down...")
        asyncio.create_task(service.stop())
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # Start the service
        await service.start()
        
        # Start processing events
        await service.process_events()
        
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt")
    except Exception as e:
        logger.error(f"Service error: {str(e)}")
        sys.exit(1)
    finally:
        await service.stop()


if __name__ == "__main__":
    asyncio.run(main())
