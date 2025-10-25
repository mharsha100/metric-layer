/**
 * ClickHouse client for querying metrics and events.
 */

const { Client } = require('clickhouse-driver');
const { config } = require('../config');
const logger = require('../utils/logger');

class ClickHouseClient {
  constructor() {
    this.client = null;
    this.connected = false;
  }

  async connect() {
    try {
      this.client = new Client({
        host: config.clickhouse.host,
        port: config.clickhouse.port,
        database: config.clickhouse.database,
        username: config.clickhouse.user,
        password: config.clickhouse.password,
        secure: config.clickhouse.secure,
        connect_timeout: config.clickhouse.connectTimeout,
        send_receive_timeout: config.clickhouse.sendReceiveTimeout
      });

      // Test connection
      await this.client.ping();
      this.connected = true;
      logger.info('Connected to ClickHouse');
    } catch (error) {
      logger.error('Failed to connect to ClickHouse:', error);
      throw error;
    }
  }

  async disconnect() {
    if (this.client) {
      await this.client.close();
      this.connected = false;
      logger.info('Disconnected from ClickHouse');
    }
  }

  async healthCheck() {
    try {
      if (!this.client) {
        return false;
      }
      await this.client.ping();
      return true;
    } catch (error) {
      logger.error('ClickHouse health check failed:', error);
      return false;
    }
  }

  async executeQuery(query, params = {}) {
    try {
      if (!this.connected) {
        await this.connect();
      }

      logger.debug('Executing ClickHouse query:', { query, params });
      const result = await this.client.query(query, params);
      return result;
    } catch (error) {
      logger.error('ClickHouse query failed:', error);
      throw error;
    }
  }

  // DAU Metrics
  async getDAUMetrics(tenantId, startDate, endDate) {
    const query = `
      SELECT 
        date,
        count(DISTINCT identity_user_id) as activeUsers,
        countIf(event_type = 'user_signup') as newUsers,
        countIf(event_type = 'user_active') as sessions,
        avgIf(toInt64OrZero(properties['session_duration']), event_type = 'user_active') as avgSessionDuration
      FROM daily_active_users_mv
      WHERE tenant_id = {tenantId:String}
        AND date >= {startDate:Date}
        AND date <= {endDate:Date}
      GROUP BY date
      ORDER BY date
    `;

    const result = await this.executeQuery(query, {
      tenantId,
      startDate: startDate.toISOString().split('T')[0],
      endDate: endDate.toISOString().split('T')[0]
    });

    return result.map(row => ({
      tenantId,
      date: new Date(row.date),
      activeUsers: row.activeUsers || 0,
      newUsers: row.newUsers || 0,
      returningUsers: (row.activeUsers || 0) - (row.newUsers || 0),
      sessions: row.sessions || 0,
      avgSessionDuration: row.avgSessionDuration || 0
    }));
  }

  async getDAUForDate(tenantId, date) {
    const query = `
      SELECT 
        count(DISTINCT identity_user_id) as activeUsers,
        countIf(event_type = 'user_signup') as newUsers,
        countIf(event_type = 'user_active') as sessions,
        avgIf(toInt64OrZero(properties['session_duration']), event_type = 'user_active') as avgSessionDuration
      FROM daily_active_users_mv
      WHERE tenant_id = {tenantId:String}
        AND date = {date:Date}
    `;

    const result = await this.executeQuery(query, {
      tenantId,
      date: date.toISOString().split('T')[0]
    });

    const row = result[0] || {};
    return {
      tenantId,
      date,
      activeUsers: row.activeUsers || 0,
      newUsers: row.newUsers || 0,
      returningUsers: (row.activeUsers || 0) - (row.newUsers || 0),
      sessions: row.sessions || 0,
      avgSessionDuration: row.avgSessionDuration || 0
    };
  }

  // MRR Metrics
  async getMRRMetrics(tenantId, startDate, endDate) {
    const query = `
      SELECT 
        year_month,
        sum(total_amount) as totalRevenue,
        count(DISTINCT unique_paying_users) as payingUsers,
        avg(total_amount / payment_count) as avgRevenuePerUser,
        groupArray(
          tuple(
            plan,
            subscription_type,
            total_amount,
            unique_paying_users
          )
        ) as subscriptionBreakdown
      FROM monthly_recurring_revenue_mv
      WHERE tenant_id = {tenantId:String}
        AND year_month >= {startYearMonth:String}
        AND year_month <= {endYearMonth:String}
      GROUP BY year_month
      ORDER BY year_month
    `;

    const startYearMonth = startDate.toISOString().substring(0, 7); // YYYY-MM
    const endYearMonth = endDate.toISOString().substring(0, 7);

    const result = await this.executeQuery(query, {
      tenantId,
      startYearMonth,
      endYearMonth
    });

    return result.map(row => ({
      tenantId,
      yearMonth: row.year_month,
      totalRevenue: row.totalRevenue || 0,
      monthlyRevenue: row.totalRevenue || 0,
      yearlyRevenue: row.totalRevenue || 0,
      payingUsers: row.payingUsers || 0,
      avgRevenuePerUser: row.avgRevenuePerUser || 0,
      subscriptionBreakdown: (row.subscriptionBreakdown || []).map(item => ({
        plan: item[0],
        subscriptionType: item[1],
        revenue: item[2],
        users: item[3]
      }))
    }));
  }

  async getMRRForMonth(tenantId, yearMonth) {
    const query = `
      SELECT 
        sum(total_amount) as totalRevenue,
        count(DISTINCT unique_paying_users) as payingUsers,
        avg(total_amount / payment_count) as avgRevenuePerUser,
        groupArray(
          tuple(
            plan,
            subscription_type,
            total_amount,
            unique_paying_users
          )
        ) as subscriptionBreakdown
      FROM monthly_recurring_revenue_mv
      WHERE tenant_id = {tenantId:String}
        AND year_month = {yearMonth:String}
    `;

    const result = await this.executeQuery(query, {
      tenantId,
      yearMonth
    });

    const row = result[0] || {};
    return {
      tenantId,
      yearMonth,
      totalRevenue: row.totalRevenue || 0,
      monthlyRevenue: row.totalRevenue || 0,
      yearlyRevenue: row.totalRevenue || 0,
      payingUsers: row.payingUsers || 0,
      avgRevenuePerUser: row.avgRevenuePerUser || 0,
      subscriptionBreakdown: (row.subscriptionBreakdown || []).map(item => ({
        plan: item[0],
        subscriptionType: item[1],
        revenue: item[2],
        users: item[3]
      }))
    };
  }

  // Event Type Metrics
  async getEventTypeMetrics(tenantId, startDate, endDate) {
    const query = `
      SELECT 
        event_type,
        sum(event_count) as count,
        sum(unique_users) as uniqueUsers,
        avgIf(toFloat64OrZero(properties['amount']), event_type = 'payment_completed') as avgValue
      FROM event_type_summary_mv
      WHERE tenant_id = {tenantId:String}
        AND date >= {startDate:Date}
        AND date <= {endDate:Date}
      GROUP BY event_type
    `;

    const result = await this.executeQuery(query, {
      tenantId,
      startDate: startDate.toISOString().split('T')[0],
      endDate: endDate.toISOString().split('T')[0]
    });

    const metrics = {
      userSignup: { count: 0, uniqueUsers: 0, conversionRate: 0, avgValue: 0 },
      userActive: { count: 0, uniqueUsers: 0, conversionRate: 0, avgValue: 0 },
      paymentCompleted: { count: 0, uniqueUsers: 0, conversionRate: 0, avgValue: 0 },
      onboardingCompleted: { count: 0, uniqueUsers: 0, conversionRate: 0, avgValue: 0 }
    };

    result.forEach(row => {
      const eventType = row.event_type;
      if (metrics[eventType]) {
        metrics[eventType] = {
          count: row.count || 0,
          uniqueUsers: row.uniqueUsers || 0,
          conversionRate: 0, // Will be calculated separately
          avgValue: row.avgValue || 0
        };
      }
    });

    // Calculate conversion rates
    const signups = metrics.userSignup.count;
    const payments = metrics.paymentCompleted.count;
    metrics.paymentCompleted.conversionRate = signups > 0 ? (payments / signups) * 100 : 0;

    return metrics;
  }

  // Performance Metrics
  async getPerformanceMetrics(tenantId, startDate, endDate) {
    const query = `
      SELECT 
        avg(avg_session_duration) as avgResponseTime,
        quantile(0.95)(avg_session_duration) as p95ResponseTime,
        countIf(avg_session_duration > 5000) / count() as errorRate,
        count() / (toUInt32({endDate:Date}) - toUInt32({startDate:Date}) + 1) as throughput
      FROM user_activity_summary_mv
      WHERE tenant_id = {tenantId:String}
        AND date >= {startDate:Date}
        AND date <= {endDate:Date}
    `;

    const result = await this.executeQuery(query, {
      tenantId,
      startDate: startDate.toISOString().split('T')[0],
      endDate: endDate.toISOString().split('T')[0]
    });

    const row = result[0] || {};
    return {
      avgResponseTime: row.avgResponseTime || 0,
      p95ResponseTime: row.p95ResponseTime || 0,
      errorRate: row.errorRate || 0,
      throughput: row.throughput || 0
    };
  }

  // Events
  async getEvents(tenantId, startDate, endDate, eventType = null, limit = 100, offset = 0) {
    let query = `
      SELECT 
        event_id,
        tenant_id,
        timestamp,
        event_type,
        identity,
        properties,
        processed_at,
        fingerprint,
        trace_id,
        hour,
        day_of_week,
        is_weekend,
        tenant_tier
      FROM events
      WHERE tenant_id = {tenantId:String}
        AND timestamp >= {startDate:DateTime}
        AND timestamp <= {endDate:DateTime}
    `;

    const params = {
      tenantId,
      startDate: startDate.toISOString(),
      endDate: endDate.toISOString()
    };

    if (eventType) {
      query += ' AND event_type = {eventType:String}';
      params.eventType = eventType;
    }

    query += ' ORDER BY timestamp DESC LIMIT {limit:UInt32} OFFSET {offset:UInt32}';
    params.limit = limit;
    params.offset = offset;

    const result = await this.executeQuery(query, params);
    return result;
  }

  async getEventsCount(tenantId, startDate, endDate, eventType = null) {
    let query = `
      SELECT count() as total
      FROM events
      WHERE tenant_id = {tenantId:String}
        AND timestamp >= {startDate:DateTime}
        AND timestamp <= {endDate:DateTime}
    `;

    const params = {
      tenantId,
      startDate: startDate.toISOString(),
      endDate: endDate.toISOString()
    };

    if (eventType) {
      query += ' AND event_type = {eventType:String}';
      params.eventType = eventType;
    }

    const result = await this.executeQuery(query, params);
    return result[0]?.total || 0;
  }

  // Tenants
  async getTenants() {
    const query = `
      SELECT 
        tenant_id,
        tenant_tier,
        min(timestamp) as created_at,
        max(timestamp) as last_active,
        count() as total_events,
        uniqExact(identity['user_id']) as active_users,
        sumIf(toFloat64OrZero(properties['amount']), event_type = 'payment_completed') as total_revenue,
        avgIf(toInt64OrZero(properties['session_duration']), event_type = 'user_active') as avg_session_duration
      FROM events
      GROUP BY tenant_id, tenant_tier
      ORDER BY last_active DESC
    `;

    const result = await this.executeQuery(query);
    return result;
  }

  async getTenantById(tenantId) {
    const query = `
      SELECT 
        tenant_id,
        tenant_tier,
        min(timestamp) as created_at,
        max(timestamp) as last_active,
        count() as total_events,
        uniqExact(identity['user_id']) as active_users,
        sumIf(toFloat64OrZero(properties['amount']), event_type = 'payment_completed') as total_revenue,
        avgIf(toInt64OrZero(properties['session_duration']), event_type = 'user_active') as avg_session_duration
      FROM events
      WHERE tenant_id = {tenantId:String}
      GROUP BY tenant_id, tenant_tier
    `;

    const result = await this.executeQuery(query, { tenantId });
    return result[0] || null;
  }

  // Analytics
  async getAnalyticsData(tenantId, startDate, endDate, groupBy = 'DAY') {
    let groupByClause;
    let dateFormat;

    switch (groupBy) {
      case 'HOUR':
        groupByClause = 'toStartOfHour(timestamp)';
        dateFormat = '%Y-%m-%d %H:00:00';
        break;
      case 'DAY':
        groupByClause = 'toDate(timestamp)';
        dateFormat = '%Y-%m-%d';
        break;
      case 'WEEK':
        groupByClause = 'toMonday(toDate(timestamp))';
        dateFormat = '%Y-%m-%d';
        break;
      case 'MONTH':
        groupByClause = 'toStartOfMonth(timestamp)';
        dateFormat = '%Y-%m-01';
        break;
      default:
        groupByClause = 'toDate(timestamp)';
        dateFormat = '%Y-%m-%d';
    }

    const query = `
      SELECT 
        ${groupByClause} as timestamp,
        count() as events,
        uniqExact(identity['user_id']) as users,
        sumIf(toFloat64OrZero(properties['amount']), event_type = 'payment_completed') as revenue,
        countIf(event_type = 'user_active') as sessions
      FROM events
      WHERE tenant_id = {tenantId:String}
        AND timestamp >= {startDate:DateTime}
        AND timestamp <= {endDate:DateTime}
      GROUP BY ${groupByClause}
      ORDER BY timestamp
    `;

    const result = await this.executeQuery(query, {
      tenantId,
      startDate: startDate.toISOString(),
      endDate: endDate.toISOString()
    });

    const data = result.map(row => ({
      timestamp: new Date(row.timestamp),
      events: row.events || 0,
      users: row.users || 0,
      revenue: row.revenue || 0,
      sessions: row.sessions || 0
    }));

    // Calculate summary
    const totalEvents = data.reduce((sum, point) => sum + point.events, 0);
    const totalUsers = Math.max(...data.map(point => point.users), 0);
    const totalRevenue = data.reduce((sum, point) => sum + point.revenue, 0);
    const days = Math.max(1, Math.ceil((endDate - startDate) / (1000 * 60 * 60 * 24)));

    return {
      data,
      summary: {
        totalEvents,
        totalUsers,
        totalRevenue,
        avgEventsPerDay: totalEvents / days,
        avgUsersPerDay: totalUsers / days,
        avgRevenuePerDay: totalRevenue / days
      }
    };
  }

  // Real-time Metrics
  async getRealtimeMetrics(tenantId) {
    const query = `
      SELECT 
        hour,
        events_per_hour as events,
        active_users_per_hour as activeUsers,
        signups_per_hour as signups,
        payments_per_hour as payments,
        revenue_per_hour as revenue
      FROM realtime_metrics_mv
      WHERE tenant_id = {tenantId:String}
        AND hour >= now() - INTERVAL 24 HOUR
      ORDER BY hour DESC
      LIMIT 25
    `;

    const result = await this.executeQuery(query, { tenantId });

    const currentHour = result[0] || {
      hour: new Date(),
      events: 0,
      activeUsers: 0,
      signups: 0,
      payments: 0,
      revenue: 0
    };

    const last24Hours = result.slice(1).map(row => ({
      hour: new Date(row.hour),
      events: row.events || 0,
      activeUsers: row.activeUsers || 0,
      signups: row.signups || 0,
      payments: row.payments || 0,
      revenue: row.revenue || 0
    }));

    // Calculate trends (simplified)
    const trends = {
      eventsTrend: calculateTrend(last24Hours.map(h => h.events)),
      usersTrend: calculateTrend(last24Hours.map(h => h.activeUsers)),
      revenueTrend: calculateTrend(last24Hours.map(h => h.revenue))
    };

    return {
      currentHour: {
        hour: new Date(currentHour.hour),
        events: currentHour.events || 0,
        activeUsers: currentHour.activeUsers || 0,
        signups: currentHour.signups || 0,
        payments: currentHour.payments || 0,
        revenue: currentHour.revenue || 0
      },
      last24Hours,
      trends
    };
  }
}

// Helper function to calculate trends
function calculateTrend(values) {
  if (values.length < 2) {
    return { direction: 'STABLE', percentage: 0, value: 0 };
  }

  const recent = values.slice(0, 3).reduce((sum, val) => sum + val, 0) / 3;
  const older = values.slice(-3).reduce((sum, val) => sum + val, 0) / 3;

  if (older === 0) {
    return { direction: 'STABLE', percentage: 0, value: recent };
  }

  const percentage = ((recent - older) / older) * 100;
  const direction = percentage > 5 ? 'UP' : percentage < -5 ? 'DOWN' : 'STABLE';

  return {
    direction,
    percentage: Math.abs(percentage),
    value: recent
  };
}

module.exports = { ClickHouseClient };
