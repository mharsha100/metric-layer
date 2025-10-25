"""
Unit tests for the processor service.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone

from src.config import Settings
from src.deduplicator import Deduplicator
from src.clickhouse_client import ClickHouseManager
from src.s3_client import S3Manager
from src.processors import EventProcessor
from src.metrics import MetricsCollector


class TestDeduplicator:
    """Test deduplication functionality."""
    
    @pytest.fixture
    def deduplicator(self):
        """Create deduplicator instance."""
        settings = Settings()
        return Deduplicator(settings)
    
    def test_generate_fingerprint(self, deduplicator):
        """Test fingerprint generation."""
        event1 = {
            "event_id": "test-1",
            "tenant_id": "tenant-A",
            "timestamp": "2025-01-26T10:00:00Z",
            "event_type": "user_signup",
            "identity": {"user_id": "u-123"}
        }
        
        event2 = {
            "event_id": "test-2",  # Different event_id
            "tenant_id": "tenant-A",
            "timestamp": "2025-01-26T10:00:00Z",
            "event_type": "user_signup",
            "identity": {"user_id": "u-123"}
        }
        
        fingerprint1 = deduplicator.generate_fingerprint(event1)
        fingerprint2 = deduplicator.generate_fingerprint(event2)
        
        # Same fingerprint for same event data (ignoring event_id)
        assert fingerprint1 == fingerprint2
        assert len(fingerprint1) == 64  # SHA256 hex length
    
    @pytest.mark.asyncio
    async def test_is_duplicate(self, deduplicator):
        """Test duplicate detection."""
        with patch('src.deduplicator.redis') as mock_redis:
            mock_client = AsyncMock()
            mock_client.exists.return_value = False
            mock_client.setex.return_value = True
            deduplicator.redis_client = mock_client
            deduplicator._connected = True
            
            event = {
                "event_id": "test-1",
                "tenant_id": "tenant-A",
                "timestamp": "2025-01-26T10:00:00Z",
                "event_type": "user_signup",
                "identity": {"user_id": "u-123"}
            }
            
            # First time should not be duplicate
            is_duplicate = await deduplicator.is_duplicate(event)
            assert not is_duplicate
            
            # Second time should be duplicate
            mock_client.exists.return_value = True
            is_duplicate = await deduplicator.is_duplicate(event)
            assert is_duplicate


class TestClickHouseManager:
    """Test ClickHouse functionality."""
    
    @pytest.fixture
    def clickhouse_manager(self):
        """Create ClickHouse manager instance."""
        settings = Settings()
        return ClickHouseManager(settings)
    
    def test_prepare_event_row(self, clickhouse_manager):
        """Test event row preparation."""
        event = {
            "event_id": "test-1",
            "tenant_id": "tenant-A",
            "timestamp": "2025-01-26T10:00:00Z",
            "event_type": "user_signup",
            "identity": {"user_id": "u-123"},
            "properties": {"plan": "premium"},
            "fingerprint": "abc123"
        }
        
        row = clickhouse_manager._prepare_event_row(event)
        
        assert row[0] == "test-1"
        assert row[1] == "tenant-A"
        assert row[2] == "2025-01-26T10:00:00Z"
        assert row[3] == "user_signup"
        assert row[4] == {"user_id": "u-123"}
        assert row[5] == {"plan": "premium"}
        assert row[6] is not None  # processed_at
        assert row[7] == "abc123"
    
    @pytest.mark.asyncio
    async def test_insert_events(self, clickhouse_manager):
        """Test event insertion."""
        with patch.object(clickhouse_manager, 'client') as mock_client:
            clickhouse_manager._connected = True
            
            events = [
                {
                    "event_id": "test-1",
                    "tenant_id": "tenant-A",
                    "timestamp": "2025-01-26T10:00:00Z",
                    "event_type": "user_signup",
                    "identity": {"user_id": "u-123"},
                    "properties": {"plan": "premium"},
                    "fingerprint": "abc123"
                }
            ]
            
            result = await clickhouse_manager.insert_events(events)
            assert result is True
            mock_client.execute.assert_called_once()


class TestEventProcessor:
    """Test event processing functionality."""
    
    @pytest.fixture
    def event_processor(self):
        """Create event processor instance."""
        settings = Settings()
        
        # Mock dependencies
        clickhouse_manager = MagicMock()
        s3_manager = MagicMock()
        deduplicator = MagicMock()
        
        return EventProcessor(clickhouse_manager, s3_manager, deduplicator)
    
    def test_apply_pii_masking(self, event_processor):
        """Test PII masking."""
        event = {
            "event_id": "test-1",
            "tenant_id": "tenant-A",
            "identity": {
                "user_id": "u-123",
                "email": "test@example.com"
            },
            "properties": {
                "plan": "premium",
                "phone": "1234567890"
            }
        }
        
        masked_event = event_processor._apply_pii_masking(event)
        
        # Email should be masked
        assert masked_event["identity"]["email"] == "t***t@example.com"
        # Phone should be masked
        assert masked_event["properties"]["phone"] == "***-***-7890"
        # Other fields should remain unchanged
        assert masked_event["identity"]["user_id"] == "u-123"
        assert masked_event["properties"]["plan"] == "premium"
    
    def test_mask_email(self, event_processor):
        """Test email masking."""
        assert event_processor._mask_email("test@example.com") == "t***t@example.com"
        assert event_processor._mask_email("a@b.com") == "a@b.com"
        assert event_processor._mask_email("ab@b.com") == "ab@b.com"
        assert event_processor._mask_email("abc@b.com") == "a*c@b.com"
    
    def test_mask_phone(self, event_processor):
        """Test phone masking."""
        assert event_processor._mask_phone("1234567890") == "***-***-7890"
        assert event_processor._mask_phone("+1234567890") == "+1-***-***-7890"
        assert event_processor._mask_phone("123-456-7890") == "***-***-7890"
    
    def test_normalize_event_type(self, event_processor):
        """Test event type normalization."""
        assert event_processor._normalize_event_type("user_signup") == "user_signup"
        assert event_processor._normalize_event_type("unknown_type") == "unknown_type"
    
    def test_get_tenant_tier(self, event_processor):
        """Test tenant tier determination."""
        assert event_processor._get_tenant_tier("tenant-A") == "premium"
        assert event_processor._get_tenant_tier("tenant-B") == "standard"
        assert event_processor._get_tenant_tier("tenant-C") == "basic"
        assert event_processor._get_tenant_tier("tenant-X") == "basic"
    
    @pytest.mark.asyncio
    async def test_process_events_batch(self, event_processor):
        """Test batch event processing."""
        # Mock dependencies
        event_processor.deduplicator.check_batch_duplicates = AsyncMock(
            return_value=[{"event_id": "test-1", "tenant_id": "tenant-A"}]
        )
        event_processor.clickhouse_manager.insert_events = AsyncMock(return_value=True)
        event_processor.s3_manager.store_events_parquet = AsyncMock(return_value=True)
        
        events = [
            {
                "event_id": "test-1",
                "tenant_id": "tenant-A",
                "timestamp": "2025-01-26T10:00:00Z",
                "event_type": "user_signup",
                "identity": {"user_id": "u-123"},
                "properties": {"plan": "premium"}
            }
        ]
        
        stats = await event_processor.process_events_batch(events)
        
        assert stats["processed"] == 1
        assert stats["duplicates"] == 0
        assert stats["errors"] == 0


class TestMetricsCollector:
    """Test metrics collection functionality."""
    
    @pytest.fixture
    def metrics_collector(self):
        """Create metrics collector instance."""
        return MetricsCollector()
    
    def test_record_events_processed(self, metrics_collector):
        """Test recording processed events."""
        metrics_collector.record_events_processed(10)
        assert metrics_collector.counters["events_processed_total"] == 10
    
    def test_record_events_duplicates(self, metrics_collector):
        """Test recording duplicate events."""
        metrics_collector.record_events_duplicates(5)
        assert metrics_collector.counters["events_duplicates_total"] == 5
    
    def test_record_events_errors(self, metrics_collector):
        """Test recording error events."""
        metrics_collector.record_events_errors(2)
        assert metrics_collector.counters["events_errors_total"] == 2
    
    def test_record_processing_time(self, metrics_collector):
        """Test recording processing time."""
        metrics_collector.record_processing_time(100.5)
        assert len(metrics_collector.histograms["event_processing_time_ms"]) == 1
        assert metrics_collector.histograms["event_processing_time_ms"][0] == 100.5
    
    def test_get_metrics(self, metrics_collector):
        """Test getting metrics."""
        metrics_collector.record_events_processed(10)
        metrics_collector.record_processing_time(100.0)
        metrics_collector.record_processing_time(200.0)
        
        metrics = metrics_collector.get_metrics()
        
        assert "counters" in metrics
        assert "gauges" in metrics
        assert "histograms" in metrics
        assert "timestamp" in metrics
        
        assert metrics["counters"]["events_processed_total"] == 10
        assert len(metrics["histograms"]["event_processing_time_ms"]["count"]) == 2
    
    def test_get_health_status(self, metrics_collector):
        """Test health status."""
        # All connections up
        metrics_collector.record_clickhouse_insert(True)
        metrics_collector.record_s3_store(True)
        metrics_collector.record_redis_connection(True)
        
        health = metrics_collector.get_health_status()
        assert health["status"] == "healthy"
        assert len(health["issues"]) == 0
        
        # ClickHouse down
        metrics_collector.record_clickhouse_insert(False)
        health = metrics_collector.get_health_status()
        assert health["status"] == "unhealthy"
        assert "ClickHouse connection down" in health["issues"]
    
    def test_reset_metrics(self, metrics_collector):
        """Test metrics reset."""
        metrics_collector.record_events_processed(10)
        assert metrics_collector.counters["events_processed_total"] == 10
        
        metrics_collector.reset_metrics()
        assert metrics_collector.counters["events_processed_total"] == 0
