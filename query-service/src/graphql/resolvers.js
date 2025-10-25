/**
 * GraphQL resolvers for the query service.
 */

const { GraphQLScalarType } = require('graphql');
const { Kind } = require('graphql/language');
const moment = require('moment');
const _ = require('lodash');

const { ClickHouseClient } = require('../clients/clickhouse');
const { RedisClient } = require('../clients/redis');
const { S3Client } = require('../clients/s3');
const logger = require('../utils/logger');

// Custom scalar types
const DateTimeScalar = new GraphQLScalarType({
  name: 'DateTime',
  description: 'Date custom scalar type',
  serialize(value) {
    return value instanceof Date ? value.toISOString() : value;
  },
  parseValue(value) {
    return new Date(value);
  },
  parseLiteral(ast) {
    if (ast.kind === Kind.STRING) {
      return new Date(ast.value);
    }
    return null;
  }
});

const JSONScalar = new GraphQLScalarType({
  name: 'JSON',
  description: 'JSON custom scalar type',
  serialize(value) {
    return value;
  },
  parseValue(value) {
    return value;
  },
  parseLiteral(ast) {
    switch (ast.kind) {
      case Kind.STRING:
      case Kind.BOOLEAN:
        return ast.value;
      case Kind.INT:
      case Kind.FLOAT:
        return parseFloat(ast.value);
      case Kind.OBJECT:
        return ast.fields.reduce((obj, field) => {
          obj[field.name.value] = JSONScalar.parseLiteral(field.value);
          return obj;
        }, {});
      case Kind.LIST:
        return ast.values.map(JSONScalar.parseLiteral);
      default:
        return null;
    }
  }
});

// Initialize clients
const clickhouse = new ClickHouseClient();
const redis = new RedisClient();
const s3 = new S3Client();

const resolvers = {
  DateTime: DateTimeScalar,
  JSON: JSONScalar,

  Query: {
    // Health check
    async health() {
      try {
        const startTime = Date.now();
        
        // Check dependencies
        const clickhouseStatus = await clickhouse.healthCheck();
        const redisStatus = await redis.healthCheck();
        const s3Status = await s3.healthCheck();
        
        const responseTime = Date.now() - startTime;
        
        return {
          status: 'healthy',
          timestamp: new Date(),
          service: 'query-service',
          version: '0.1.0',
          uptime: process.uptime(),
          dependencies: {
            clickhouse: {
              status: clickhouseStatus ? 'healthy' : 'unhealthy',
              responseTime: clickhouseStatus ? responseTime : null,
              lastChecked: new Date()
            },
            redis: {
              status: redisStatus ? 'healthy' : 'unhealthy',
              responseTime: redisStatus ? responseTime : null,
              lastChecked: new Date()
            },
            s3: {
              status: s3Status ? 'healthy' : 'unhealthy',
              responseTime: s3Status ? responseTime : null,
              lastChecked: new Date()
            }
          }
        };
      } catch (error) {
        logger.error('Health check failed:', error);
        return {
          status: 'unhealthy',
          timestamp: new Date(),
          service: 'query-service',
          version: '0.1.0',
          uptime: process.uptime(),
          dependencies: {
            clickhouse: { status: 'unhealthy', responseTime: null, lastChecked: new Date() },
            redis: { status: 'unhealthy', responseTime: null, lastChecked: new Date() },
            s3: { status: 'unhealthy', responseTime: null, lastChecked: new Date() }
          }
        };
      }
    },

    // Metrics query
    async metrics(parent, { tenantId, startDate, endDate }, context) {
      try {
        logger.info(`Fetching metrics for tenant ${tenantId}`, { 
          startDate: startDate.toISOString(), 
          endDate: endDate.toISOString(),
          traceId: context.traceId 
        });

        // Fetch all metrics in parallel
        const [dauData, mrrData, eventData, performanceData] = await Promise.all([
          clickhouse.getDAUMetrics(tenantId, startDate, endDate),
          clickhouse.getMRRMetrics(tenantId, startDate, endDate),
          clickhouse.getEventTypeMetrics(tenantId, startDate, endDate),
          clickhouse.getPerformanceMetrics(tenantId, startDate, endDate)
        ]);

        return {
          tenantId,
          period: { startDate, endDate },
          summary: {
            totalEvents: _.sumBy(dauData, 'events') || 0,
            uniqueUsers: _.maxBy(dauData, 'activeUsers')?.activeUsers || 0,
            totalRevenue: _.sumBy(mrrData, 'totalRevenue') || 0,
            avgSessionDuration: _.meanBy(dauData, 'avgSessionDuration') || 0,
            conversionRate: calculateConversionRate(eventData)
          },
          dau: dauData,
          mrr: mrrData,
          events: eventData,
          performance: performanceData
        };
      } catch (error) {
        logger.error('Error fetching metrics:', error);
        throw new Error(`Failed to fetch metrics: ${error.message}`);
      }
    },

    // DAU query
    async dau(parent, { tenantId, date }, context) {
      try {
        logger.info(`Fetching DAU for tenant ${tenantId}`, { 
          date: date.toISOString(),
          traceId: context.traceId 
        });

        const dauData = await clickhouse.getDAUForDate(tenantId, date);
        
        return {
          tenantId,
          date,
          activeUsers: dauData.activeUsers || 0,
          newUsers: dauData.newUsers || 0,
          returningUsers: dauData.returningUsers || 0,
          sessions: dauData.sessions || 0,
          avgSessionDuration: dauData.avgSessionDuration || 0
        };
      } catch (error) {
        logger.error('Error fetching DAU:', error);
        throw new Error(`Failed to fetch DAU: ${error.message}`);
      }
    },

    // MRR query
    async mrr(parent, { tenantId, yearMonth }, context) {
      try {
        logger.info(`Fetching MRR for tenant ${tenantId}`, { 
          yearMonth,
          traceId: context.traceId 
        });

        const mrrData = await clickhouse.getMRRForMonth(tenantId, yearMonth);
        
        return {
          tenantId,
          yearMonth,
          totalRevenue: mrrData.totalRevenue || 0,
          monthlyRevenue: mrrData.monthlyRevenue || 0,
          yearlyRevenue: mrrData.yearlyRevenue || 0,
          payingUsers: mrrData.payingUsers || 0,
          avgRevenuePerUser: mrrData.avgRevenuePerUser || 0,
          subscriptionBreakdown: mrrData.subscriptionBreakdown || []
        };
      } catch (error) {
        logger.error('Error fetching MRR:', error);
        throw new Error(`Failed to fetch MRR: ${error.message}`);
      }
    },

    // Events query
    async events(parent, { tenantId, startDate, endDate, eventType, limit = 100, offset = 0 }, context) {
      try {
        logger.info(`Fetching events for tenant ${tenantId}`, { 
          startDate: startDate.toISOString(), 
          endDate: endDate.toISOString(),
          eventType,
          limit,
          offset,
          traceId: context.traceId 
        });

        const events = await clickhouse.getEvents(tenantId, startDate, endDate, eventType, limit, offset);
        const totalCount = await clickhouse.getEventsCount(tenantId, startDate, endDate, eventType);

        const edges = events.map((event, index) => ({
          node: {
            ...event,
            enrichment: {
              hour: event.hour || 0,
              dayOfWeek: event.day_of_week || 0,
              isWeekend: event.is_weekend === 1,
              tenantTier: event.tenant_tier || 'basic'
            }
          },
          cursor: Buffer.from(`${offset + index}`).toString('base64')
        }));

        return {
          edges,
          pageInfo: {
            hasNextPage: offset + limit < totalCount,
            hasPreviousPage: offset > 0,
            startCursor: edges.length > 0 ? edges[0].cursor : null,
            endCursor: edges.length > 0 ? edges[edges.length - 1].cursor : null
          },
          totalCount
        };
      } catch (error) {
        logger.error('Error fetching events:', error);
        throw new Error(`Failed to fetch events: ${error.message}`);
      }
    },

    // Tenants query
    async tenants(parent, args, context) {
      try {
        logger.info('Fetching tenants', { traceId: context.traceId });
        
        const tenants = await clickhouse.getTenants();
        
        return tenants.map(tenant => ({
          id: tenant.tenant_id,
          name: tenant.name || tenant.tenant_id,
          tier: tenant.tenant_tier || 'basic',
          status: tenant.status || 'active',
          createdAt: tenant.created_at || new Date(),
          lastActive: tenant.last_active || new Date(),
          metrics: {
            totalEvents: tenant.total_events || 0,
            activeUsers: tenant.active_users || 0,
            totalRevenue: tenant.total_revenue || 0,
            avgSessionDuration: tenant.avg_session_duration || 0
          }
        }));
      } catch (error) {
        logger.error('Error fetching tenants:', error);
        throw new Error(`Failed to fetch tenants: ${error.message}`);
      }
    },

    // Tenant query
    async tenant(parent, { id }, context) {
      try {
        logger.info(`Fetching tenant ${id}`, { traceId: context.traceId });
        
        const tenant = await clickhouse.getTenantById(id);
        
        if (!tenant) {
          return null;
        }

        return {
          id: tenant.tenant_id,
          name: tenant.name || tenant.tenant_id,
          tier: tenant.tenant_tier || 'basic',
          status: tenant.status || 'active',
          createdAt: tenant.created_at || new Date(),
          lastActive: tenant.last_active || new Date(),
          metrics: {
            totalEvents: tenant.total_events || 0,
            activeUsers: tenant.active_users || 0,
            totalRevenue: tenant.total_revenue || 0,
            avgSessionDuration: tenant.avg_session_duration || 0
          }
        };
      } catch (error) {
        logger.error('Error fetching tenant:', error);
        throw new Error(`Failed to fetch tenant: ${error.message}`);
      }
    },

    // Analytics query
    async analytics(parent, { tenantId, startDate, endDate, groupBy = 'DAY' }, context) {
      try {
        logger.info(`Fetching analytics for tenant ${tenantId}`, { 
          startDate: startDate.toISOString(), 
          endDate: endDate.toISOString(),
          groupBy,
          traceId: context.traceId 
        });

        const analyticsData = await clickhouse.getAnalyticsData(tenantId, startDate, endDate, groupBy);
        
        return {
          tenantId,
          period: { startDate, endDate },
          groupBy,
          data: analyticsData.data || [],
          summary: analyticsData.summary || {
            totalEvents: 0,
            totalUsers: 0,
            totalRevenue: 0,
            avgEventsPerDay: 0,
            avgUsersPerDay: 0,
            avgRevenuePerDay: 0
          }
        };
      } catch (error) {
        logger.error('Error fetching analytics:', error);
        throw new Error(`Failed to fetch analytics: ${error.message}`);
      }
    },

    // Real-time metrics query
    async realtimeMetrics(parent, { tenantId }, context) {
      try {
        logger.info(`Fetching real-time metrics for tenant ${tenantId}`, { 
          traceId: context.traceId 
        });

        const realtimeData = await clickhouse.getRealtimeMetrics(tenantId);
        
        return {
          tenantId,
          timestamp: new Date(),
          currentHour: realtimeData.currentHour || {
            hour: new Date(),
            events: 0,
            activeUsers: 0,
            signups: 0,
            payments: 0,
            revenue: 0
          },
          last24Hours: realtimeData.last24Hours || [],
          trends: realtimeData.trends || {
            eventsTrend: { direction: 'STABLE', percentage: 0, value: 0 },
            usersTrend: { direction: 'STABLE', percentage: 0, value: 0 },
            revenueTrend: { direction: 'STABLE', percentage: 0, value: 0 }
          }
        };
      } catch (error) {
        logger.error('Error fetching real-time metrics:', error);
        throw new Error(`Failed to fetch real-time metrics: ${error.message}`);
      }
    }
  }
};

// Helper functions
function calculateConversionRate(eventData) {
  if (!eventData || !eventData.userSignup || !eventData.paymentCompleted) {
    return 0;
  }
  
  const signups = eventData.userSignup.count || 0;
  const payments = eventData.paymentCompleted.count || 0;
  
  return signups > 0 ? (payments / signups) * 100 : 0;
}

module.exports = { resolvers };
