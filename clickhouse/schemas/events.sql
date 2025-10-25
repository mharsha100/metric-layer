-- ClickHouse Schema for Events Table
-- This table stores the canonical event data after processing

CREATE TABLE IF NOT EXISTS events (
    event_id String,
    tenant_id String,
    timestamp DateTime64(3),
    event_type String,
    identity Map(String, String),
    properties Map(String, String),
    processed_at DateTime64(3) DEFAULT now64(3),
    fingerprint String,
    trace_id String,
    -- Enrichment fields
    hour UInt8 MATERIALIZED toHour(timestamp),
    day_of_week UInt8 MATERIALIZED toDayOfWeek(timestamp),
    is_weekend UInt8 MATERIALIZED if(toDayOfWeek(timestamp) >= 6, 1, 0),
    tenant_tier String DEFAULT 'basic',
    -- Partitioning and ordering
    date Date MATERIALIZED toDate(timestamp)
) ENGINE = MergeTree()
PARTITION BY (tenant_id, date)
ORDER BY (tenant_id, timestamp, event_id)
SETTINGS index_granularity = 8192;

-- Create indexes for common queries
CREATE INDEX IF NOT EXISTS idx_event_type ON events (event_type) TYPE bloom_filter GRANULARITY 1;
CREATE INDEX IF NOT EXISTS idx_identity_user_id ON events (identity['user_id']) TYPE bloom_filter GRANULARITY 1;
CREATE INDEX IF NOT EXISTS idx_properties_plan ON events (properties['plan']) TYPE bloom_filter GRANULARITY 1;
CREATE INDEX IF NOT EXISTS idx_tenant_tier ON events (tenant_tier) TYPE bloom_filter GRANULARITY 1;
CREATE INDEX IF NOT EXISTS idx_fingerprint ON events (fingerprint) TYPE bloom_filter GRANULARITY 1;
