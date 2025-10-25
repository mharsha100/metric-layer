"""
Metrics collection for the processor service.
"""

import logging
from datetime import datetime, timezone
from typing import Dict, Any
from collections import defaultdict, deque
import asyncio

logger = logging.getLogger(__name__)


class MetricsCollector:
    """Metrics collector for processor service."""
    
    def __init__(self):
        self.counters = defaultdict(int)
        self.gauges = defaultdict(float)
        self.histograms = defaultdict(list)
        self.timestamps = defaultdict(deque)
        
        # Initialize metrics
        self._initialize_metrics()
    
    def _initialize_metrics(self):
        """Initialize default metrics."""
        self.counters.update({
            "events_processed_total": 0,
            "events_duplicates_total": 0,
            "events_errors_total": 0,
            "clickhouse_inserts_total": 0,
            "s3_stores_total": 0,
            "kafka_messages_consumed_total": 0
        })
        
        self.gauges.update({
            "events_processing_rate": 0.0,
            "clickhouse_connection_status": 0.0,
            "s3_connection_status": 0.0,
            "redis_connection_status": 0.0,
            "memory_usage_mb": 0.0
        })
    
    def record_events_processed(self, count: int):
        """Record processed events."""
        self.counters["events_processed_total"] += count
        self._update_processing_rate()
    
    def record_events_duplicates(self, count: int):
        """Record duplicate events."""
        self.counters["events_duplicates_total"] += count
    
    def record_events_errors(self, count: int):
        """Record error events."""
        self.counters["events_errors_total"] += count
    
    def record_clickhouse_insert(self, success: bool):
        """Record ClickHouse insert operation."""
        if success:
            self.counters["clickhouse_inserts_total"] += 1
            self.gauges["clickhouse_connection_status"] = 1.0
        else:
            self.gauges["clickhouse_connection_status"] = 0.0
    
    def record_s3_store(self, success: bool):
        """Record S3 store operation."""
        if success:
            self.counters["s3_stores_total"] += 1
            self.gauges["s3_connection_status"] = 1.0
        else:
            self.gauges["s3_connection_status"] = 0.0
    
    def record_kafka_message(self):
        """Record Kafka message consumption."""
        self.counters["kafka_messages_consumed_total"] += 1
    
    def record_processing_time(self, duration_ms: float):
        """Record event processing time."""
        self.histograms["event_processing_time_ms"].append(duration_ms)
        
        # Keep only last 1000 measurements
        if len(self.histograms["event_processing_time_ms"]) > 1000:
            self.histograms["event_processing_time_ms"] = \
                self.histograms["event_processing_time_ms"][-1000:]
    
    def record_redis_connection(self, connected: bool):
        """Record Redis connection status."""
        self.gauges["redis_connection_status"] = 1.0 if connected else 0.0
    
    def _update_processing_rate(self):
        """Update events processing rate."""
        now = datetime.now(timezone.utc)
        self.timestamps["events_processed"].append(now)
        
        # Keep only timestamps from last minute
        cutoff_time = now.timestamp() - 60
        while (self.timestamps["events_processed"] and 
               self.timestamps["events_processed"][0].timestamp() < cutoff_time):
            self.timestamps["events_processed"].popleft()
        
        # Calculate rate (events per second)
        count = len(self.timestamps["events_processed"])
        self.gauges["events_processing_rate"] = count / 60.0
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get all metrics."""
        return {
            "counters": dict(self.counters),
            "gauges": dict(self.gauges),
            "histograms": {
                name: {
                    "count": len(values),
                    "min": min(values) if values else 0,
                    "max": max(values) if values else 0,
                    "avg": sum(values) / len(values) if values else 0,
                    "p50": self._percentile(values, 50) if values else 0,
                    "p95": self._percentile(values, 95) if values else 0,
                    "p99": self._percentile(values, 99) if values else 0
                }
                for name, values in self.histograms.items()
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    
    def _percentile(self, values: list, percentile: int) -> float:
        """Calculate percentile of values."""
        if not values:
            return 0.0
        
        sorted_values = sorted(values)
        index = int(len(sorted_values) * percentile / 100)
        index = min(index, len(sorted_values) - 1)
        
        return sorted_values[index]
    
    def get_health_status(self) -> Dict[str, Any]:
        """Get health status based on metrics."""
        status = "healthy"
        issues = []
        
        # Check connection statuses
        if self.gauges["clickhouse_connection_status"] == 0.0:
            issues.append("ClickHouse connection down")
            status = "unhealthy"
        
        if self.gauges["s3_connection_status"] == 0.0:
            issues.append("S3 connection down")
            status = "degraded"
        
        if self.gauges["redis_connection_status"] == 0.0:
            issues.append("Redis connection down")
            status = "degraded"
        
        # Check error rate
        total_events = self.counters["events_processed_total"] + self.counters["events_errors_total"]
        if total_events > 0:
            error_rate = self.counters["events_errors_total"] / total_events
            if error_rate > 0.1:  # More than 10% error rate
                issues.append(f"High error rate: {error_rate:.2%}")
                status = "unhealthy"
        
        return {
            "status": status,
            "issues": issues,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    
    def reset_metrics(self):
        """Reset all metrics."""
        self.counters.clear()
        self.gauges.clear()
        self.histograms.clear()
        self.timestamps.clear()
        self._initialize_metrics()
        
        logger.info("Metrics reset")
