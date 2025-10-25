-- Materialized Views for Real-time Metrics
-- These views automatically compute metrics as events are ingested

-- Daily Active Users (DAU) Materialized View
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_active_users_mv
ENGINE = SummingMergeTree()
PARTITION BY (tenant_id, date)
ORDER BY (tenant_id, date, identity_user_id)
AS SELECT
    tenant_id,
    date,
    identity['user_id'] as identity_user_id,
    count() as daily_events,
    uniqExact(identity['user_id']) as is_active,
    min(timestamp) as first_seen,
    max(timestamp) as last_seen
FROM events
WHERE event_type IN ('user_signup', 'user_active', 'onboarding_completed')
GROUP BY tenant_id, date, identity['user_id'];

-- Monthly Recurring Revenue (MRR) Materialized View
CREATE MATERIALIZED VIEW IF NOT EXISTS monthly_recurring_revenue_mv
ENGINE = SummingMergeTree()
PARTITION BY (tenant_id, year_month)
ORDER BY (tenant_id, year_month, subscription_type)
AS SELECT
    tenant_id,
    toYYYYMM(timestamp) as year_month,
    properties['subscription_type'] as subscription_type,
    properties['plan'] as plan,
    sum(toFloat64OrZero(properties['amount'])) as total_amount,
    count() as payment_count,
    uniqExact(identity['user_id']) as unique_paying_users
FROM events
WHERE event_type = 'payment_completed'
  AND properties['subscription_type'] IN ('monthly', 'yearly')
GROUP BY tenant_id, year_month, subscription_type, plan;

-- User Activity Summary Materialized View
CREATE MATERIALIZED VIEW IF NOT EXISTS user_activity_summary_mv
ENGINE = SummingMergeTree()
PARTITION BY (tenant_id, date)
ORDER BY (tenant_id, date, identity_user_id)
AS SELECT
    tenant_id,
    date,
    identity['user_id'] as identity_user_id,
    countIf(event_type = 'user_active') as active_sessions,
    sumIf(toInt64OrZero(properties['session_duration']), event_type = 'user_active') as total_session_duration,
    sumIf(toInt64OrZero(properties['page_views']), event_type = 'user_active') as total_page_views,
    sumIf(toInt64OrZero(properties['actions']), event_type = 'user_active') as total_actions,
    avgIf(toInt64OrZero(properties['session_duration']), event_type = 'user_active') as avg_session_duration
FROM events
WHERE event_type = 'user_active'
GROUP BY tenant_id, date, identity['user_id'];

-- Event Type Summary Materialized View
CREATE MATERIALIZED VIEW IF NOT EXISTS event_type_summary_mv
ENGINE = SummingMergeTree()
PARTITION BY (tenant_id, date)
ORDER BY (tenant_id, date, event_type)
AS SELECT
    tenant_id,
    date,
    event_type,
    count() as event_count,
    uniqExact(identity['user_id']) as unique_users,
    uniqExact(identity['device_id']) as unique_devices,
    countIf(hour >= 9 AND hour <= 17) as business_hours_events,
    countIf(is_weekend = 1) as weekend_events
FROM events
GROUP BY tenant_id, date, event_type;

-- Tenant Performance Summary Materialized View
CREATE MATERIALIZED VIEW IF NOT EXISTS tenant_performance_mv
ENGINE = SummingMergeTree()
PARTITION BY (tenant_id, date)
ORDER BY (tenant_id, date)
AS SELECT
    tenant_id,
    date,
    tenant_tier,
    count() as total_events,
    uniqExact(identity['user_id']) as unique_users,
    uniqExact(identity['device_id']) as unique_devices,
    countIf(event_type = 'user_signup') as signups,
    countIf(event_type = 'user_active') as active_users,
    countIf(event_type = 'payment_completed') as payments,
    sumIf(toFloat64OrZero(properties['amount']), event_type = 'payment_completed') as total_revenue,
    avgIf(toInt64OrZero(properties['session_duration']), event_type = 'user_active') as avg_session_duration
FROM events
GROUP BY tenant_id, date, tenant_tier;

-- Real-time Metrics Summary (for dashboard)
CREATE MATERIALIZED VIEW IF NOT EXISTS realtime_metrics_mv
ENGINE = SummingMergeTree()
PARTITION BY (tenant_id, hour)
ORDER BY (tenant_id, hour)
AS SELECT
    tenant_id,
    toStartOfHour(timestamp) as hour,
    count() as events_per_hour,
    uniqExact(identity['user_id']) as active_users_per_hour,
    countIf(event_type = 'user_signup') as signups_per_hour,
    countIf(event_type = 'payment_completed') as payments_per_hour,
    sumIf(toFloat64OrZero(properties['amount']), event_type = 'payment_completed') as revenue_per_hour
FROM events
GROUP BY tenant_id, hour;
