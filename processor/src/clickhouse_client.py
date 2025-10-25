"""
ClickHouse client for storing and querying events.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
import clickhouse_driver
from clickhouse_driver import Client as ClickHouseClient

from src.config import Settings

logger = logging.getLogger(__name__)


class ClickHouseManager:
    """ClickHouse database manager."""
    
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client: Optional[ClickHouseClient] = None
        self._connected = False
        
    async def connect(self):
        """Connect to ClickHouse."""
        try:
            # Create ClickHouse client
            self.client = ClickHouseClient(
                host=self.settings.clickhouse_host,
                port=self.settings.clickhouse_port,
                user=self.settings.clickhouse_user,
                password=self.settings.clickhouse_password,
                database=self.settings.clickhouse_database,
                secure=self.settings.clickhouse_secure,
                connect_timeout=10,
                send_receive_timeout=30
            )
            
            # Test connection
            result = self.client.execute("SELECT 1")
            if result and result[0][0] == 1:
                self._connected = True
                logger.info("Connected to ClickHouse")
            else:
                raise Exception("ClickHouse connection test failed")
                
        except Exception as e:
            logger.error(f"Failed to connect to ClickHouse: {str(e)}")
            raise
    
    async def close(self):
        """Close ClickHouse connection."""
        if self.client:
            self.client.disconnect()
            self._connected = False
            logger.info("ClickHouse connection closed")
    
    def is_connected(self) -> bool:
        """Check if ClickHouse is connected."""
        return self._connected
    
    async def insert_events(self, events: List[Dict[str, Any]]) -> bool:
        """
        Insert events into ClickHouse.
        
        Args:
            events: List of events to insert
            
        Returns:
            True if successful, False otherwise
        """
        if not self._connected or not self.client:
            logger.error("ClickHouse not connected")
            return False
        
        if not events:
            return True
        
        try:
            # Prepare data for insertion
            insert_data = []
            for event in events:
                # Convert event to ClickHouse format
                row = self._prepare_event_row(event)
                insert_data.append(row)
            
            # Insert data
            query = """
            INSERT INTO events (
                event_id, tenant_id, timestamp, event_type,
                identity, properties, processed_at, fingerprint
            ) VALUES
            """
            
            self.client.execute(query, insert_data)
            
            logger.info(f"Inserted {len(events)} events into ClickHouse")
            return True
            
        except Exception as e:
            logger.error(f"Error inserting events: {str(e)}")
            return False
    
    def _prepare_event_row(self, event: Dict[str, Any]) -> tuple:
        """Prepare event data for ClickHouse insertion."""
        return (
            event.get("event_id"),
            event.get("tenant_id"),
            event.get("timestamp"),
            event.get("event_type"),
            event.get("identity", {}),
            event.get("properties", {}),
            datetime.now(timezone.utc),
            event.get("fingerprint")
        )
    
    async def query_events(self, query: str, params: Dict[str, Any] = None) -> List[tuple]:
        """
        Execute a query against ClickHouse.
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            Query results
        """
        if not self._connected or not self.client:
            logger.error("ClickHouse not connected")
            return []
        
        try:
            if params:
                result = self.client.execute(query, params)
            else:
                result = self.client.execute(query)
            
            return result
            
        except Exception as e:
            logger.error(f"Error executing query: {str(e)}")
            return []
    
    async def get_dau_for_tenant(self, tenant_id: str, date: str) -> int:
        """
        Get Daily Active Users for a tenant on a specific date.
        
        Args:
            tenant_id: Tenant identifier
            date: Date in YYYY-MM-DD format
            
        Returns:
            Number of daily active users
        """
        query = """
        SELECT count(DISTINCT identity['user_id']) as dau
        FROM events
        WHERE tenant_id = %(tenant_id)s
          AND toDate(timestamp) = %(date)s
          AND event_type IN ('user_signup', 'user_active', 'onboarding_completed')
        """
        
        params = {"tenant_id": tenant_id, "date": date}
        result = await self.query_events(query, params)
        
        if result:
            return result[0][0]
        return 0
    
    async def get_mrr_for_tenant(self, tenant_id: str, year_month: str) -> float:
        """
        Get Monthly Recurring Revenue for a tenant.
        
        Args:
            tenant_id: Tenant identifier
            year_month: Year-month in YYYY-MM format
            
        Returns:
            Monthly recurring revenue
        """
        query = """
        SELECT sum(toFloat64OrZero(properties['amount'])) as mrr
        FROM events
        WHERE tenant_id = %(tenant_id)s
          AND toYYYYMM(timestamp) = %(year_month)s
          AND event_type = 'payment_completed'
          AND properties['subscription_type'] IN ('monthly', 'yearly')
        """
        
        params = {"tenant_id": tenant_id, "year_month": year_month}
        result = await self.query_events(query, params)
        
        if result and result[0][0]:
            return float(result[0][0])
        return 0.0
    
    async def get_event_counts_by_type(self, tenant_id: str, start_date: str, end_date: str) -> Dict[str, int]:
        """
        Get event counts by type for a tenant within a date range.
        
        Args:
            tenant_id: Tenant identifier
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            
        Returns:
            Dictionary of event type to count
        """
        query = """
        SELECT event_type, count() as count
        FROM events
        WHERE tenant_id = %(tenant_id)s
          AND toDate(timestamp) >= %(start_date)s
          AND toDate(timestamp) <= %(end_date)s
        GROUP BY event_type
        ORDER BY count DESC
        """
        
        params = {
            "tenant_id": tenant_id,
            "start_date": start_date,
            "end_date": end_date
        }
        
        result = await self.query_events(query, params)
        
        return {row[0]: row[1] for row in result}
    
    async def refresh_materialized_views(self):
        """Refresh all materialized views."""
        if not self._connected or not self.client:
            logger.error("ClickHouse not connected")
            return
        
        try:
            # Refresh DAU materialized view
            self.client.execute("SYSTEM REFRESH MATERIALIZED VIEW daily_active_users_mv")
            logger.info("Refreshed daily_active_users_mv")
            
            # Refresh MRR materialized view
            self.client.execute("SYSTEM REFRESH MATERIALIZED VIEW monthly_recurring_revenue_mv")
            logger.info("Refreshed monthly_recurring_revenue_mv")
            
            # Refresh user activity summary
            self.client.execute("SYSTEM REFRESH MATERIALIZED VIEW user_activity_summary_mv")
            logger.info("Refreshed user_activity_summary_mv")
            
            # Refresh event type summary
            self.client.execute("SYSTEM REFRESH MATERIALIZED VIEW event_type_summary_mv")
            logger.info("Refreshed event_type_summary_mv")
            
        except Exception as e:
            logger.error(f"Error refreshing materialized views: {str(e)}")
    
    async def get_table_stats(self) -> Dict[str, Any]:
        """Get table statistics."""
        if not self._connected or not self.client:
            return {"connected": False}
        
        try:
            # Get events table stats
            events_stats = self.client.execute("""
                SELECT 
                    count() as total_events,
                    count(DISTINCT tenant_id) as total_tenants,
                    min(timestamp) as earliest_event,
                    max(timestamp) as latest_event
                FROM events
            """)
            
            if events_stats:
                return {
                    "connected": True,
                    "total_events": events_stats[0][0],
                    "total_tenants": events_stats[0][1],
                    "earliest_event": str(events_stats[0][2]),
                    "latest_event": str(events_stats[0][3])
                }
            
        except Exception as e:
            logger.error(f"Error getting table stats: {str(e)}")
        
        return {"connected": True, "error": "Failed to get stats"}
