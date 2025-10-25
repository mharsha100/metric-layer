/**
 * Metrics API routes.
 */

const express = require('express');
const { body, query, param, validationResult } = require('express-validator');
const { ClickHouseClient } = require('../clients/clickhouse');
const { RedisClient } = require('../clients/redis');
const { asyncHandler, ValidationError } = require('../middleware/errorHandler');
const logger = require('../utils/logger');

const router = express.Router();

// Initialize clients
const clickhouse = new ClickHouseClient();
const redis = new RedisClient();

// Validation middleware
const validateRequest = (req, res, next) => {
  const errors = validationResult(req);
  if (!errors.isEmpty()) {
    throw new ValidationError(errors.array().map(err => err.msg).join(', '));
  }
  next();
};

// Get metrics for a tenant
router.get('/:tenantId',
  param('tenantId').isString().notEmpty().withMessage('Tenant ID is required'),
  query('startDate').isISO8601().withMessage('Start date must be a valid ISO 8601 date'),
  query('endDate').isISO8601().withMessage('End date must be a valid ISO 8601 date'),
  validateRequest,
  asyncHandler(async (req, res) => {
    const { tenantId } = req.params;
    const { startDate, endDate } = req.query;
    
    logger.info(`Fetching metrics for tenant ${tenantId}`, {
      startDate,
      endDate,
      traceId: req.traceId
    });

    // Validate tenant access
    if (req.tenantId !== tenantId) {
      return res.status(403).json({
        error: 'Access denied',
        message: `Access denied for tenant ${tenantId}`,
        timestamp: new Date().toISOString()
      });
    }

    // Generate cache key
    const cacheKey = redis.generateCacheKey('metrics', {
      tenantId,
      startDate,
      endDate
    });

    // Try cache first
    const cached = await redis.get(cacheKey);
    if (cached) {
      logger.debug('Cache hit for metrics', { tenantId, traceId: req.traceId });
      return res.json(cached);
    }

    // Fetch from ClickHouse
    const [dauData, mrrData, eventData, performanceData] = await Promise.all([
      clickhouse.getDAUMetrics(tenantId, new Date(startDate), new Date(endDate)),
      clickhouse.getMRRMetrics(tenantId, new Date(startDate), new Date(endDate)),
      clickhouse.getEventTypeMetrics(tenantId, new Date(startDate), new Date(endDate)),
      clickhouse.getPerformanceMetrics(tenantId, new Date(startDate), new Date(endDate))
    ]);

    const metrics = {
      tenantId,
      period: { startDate, endDate },
      summary: {
        totalEvents: dauData.reduce((sum, day) => sum + (day.sessions || 0), 0),
        uniqueUsers: Math.max(...dauData.map(day => day.activeUsers || 0), 0),
        totalRevenue: mrrData.reduce((sum, month) => sum + (month.totalRevenue || 0), 0),
        avgSessionDuration: dauData.reduce((sum, day) => sum + (day.avgSessionDuration || 0), 0) / dauData.length || 0,
        conversionRate: calculateConversionRate(eventData)
      },
      dau: dauData,
      mrr: mrrData,
      events: eventData,
      performance: performanceData,
      timestamp: new Date().toISOString()
    };

    // Cache the result
    await redis.set(cacheKey, metrics, 300); // 5 minutes

    res.json(metrics);
  })
);

// Get DAU for a specific date
router.get('/:tenantId/dau/:date',
  param('tenantId').isString().notEmpty().withMessage('Tenant ID is required'),
  param('date').isISO8601().withMessage('Date must be a valid ISO 8601 date'),
  validateRequest,
  asyncHandler(async (req, res) => {
    const { tenantId, date } = req.params;
    
    logger.info(`Fetching DAU for tenant ${tenantId}`, {
      date,
      traceId: req.traceId
    });

    // Validate tenant access
    if (req.tenantId !== tenantId) {
      return res.status(403).json({
        error: 'Access denied',
        message: `Access denied for tenant ${tenantId}`,
        timestamp: new Date().toISOString()
      });
    }

    const cacheKey = redis.generateCacheKey('dau', { tenantId, date });
    const cached = await redis.get(cacheKey);
    
    if (cached) {
      logger.debug('Cache hit for DAU', { tenantId, traceId: req.traceId });
      return res.json(cached);
    }

    const dauData = await clickhouse.getDAUForDate(tenantId, new Date(date));
    
    // Cache the result
    await redis.set(cacheKey, dauData, 300); // 5 minutes

    res.json(dauData);
  })
);

// Get MRR for a specific month
router.get('/:tenantId/mrr/:yearMonth',
  param('tenantId').isString().notEmpty().withMessage('Tenant ID is required'),
  param('yearMonth').matches(/^\d{4}-\d{2}$/).withMessage('Year-month must be in YYYY-MM format'),
  validateRequest,
  asyncHandler(async (req, res) => {
    const { tenantId, yearMonth } = req.params;
    
    logger.info(`Fetching MRR for tenant ${tenantId}`, {
      yearMonth,
      traceId: req.traceId
    });

    // Validate tenant access
    if (req.tenantId !== tenantId) {
      return res.status(403).json({
        error: 'Access denied',
        message: `Access denied for tenant ${tenantId}`,
        timestamp: new Date().toISOString()
      });
    }

    const cacheKey = redis.generateCacheKey('mrr', { tenantId, yearMonth });
    const cached = await redis.get(cacheKey);
    
    if (cached) {
      logger.debug('Cache hit for MRR', { tenantId, traceId: req.traceId });
      return res.json(cached);
    }

    const mrrData = await clickhouse.getMRRForMonth(tenantId, yearMonth);
    
    // Cache the result
    await redis.set(cacheKey, mrrData, 600); // 10 minutes

    res.json(mrrData);
  })
);

// Get events for a tenant
router.get('/:tenantId/events',
  param('tenantId').isString().notEmpty().withMessage('Tenant ID is required'),
  query('startDate').isISO8601().withMessage('Start date must be a valid ISO 8601 date'),
  query('endDate').isISO8601().withMessage('End date must be a valid ISO 8601 date'),
  query('eventType').optional().isString().withMessage('Event type must be a string'),
  query('limit').optional().isInt({ min: 1, max: 1000 }).withMessage('Limit must be between 1 and 1000'),
  query('offset').optional().isInt({ min: 0 }).withMessage('Offset must be a non-negative integer'),
  validateRequest,
  asyncHandler(async (req, res) => {
    const { tenantId } = req.params;
    const { startDate, endDate, eventType, limit = 100, offset = 0 } = req.query;
    
    logger.info(`Fetching events for tenant ${tenantId}`, {
      startDate,
      endDate,
      eventType,
      limit,
      offset,
      traceId: req.traceId
    });

    // Validate tenant access
    if (req.tenantId !== tenantId) {
      return res.status(403).json({
        error: 'Access denied',
        message: `Access denied for tenant ${tenantId}`,
        timestamp: new Date().toISOString()
      });
    }

    const cacheKey = redis.generateCacheKey('events', {
      tenantId,
      startDate,
      endDate,
      eventType,
      limit,
      offset
    });
    
    const cached = await redis.get(cacheKey);
    if (cached) {
      logger.debug('Cache hit for events', { tenantId, traceId: req.traceId });
      return res.json(cached);
    }

    const [events, totalCount] = await Promise.all([
      clickhouse.getEvents(tenantId, new Date(startDate), new Date(endDate), eventType, parseInt(limit), parseInt(offset)),
      clickhouse.getEventsCount(tenantId, new Date(startDate), new Date(endDate), eventType)
    ]);

    const result = {
      tenantId,
      events: events.map(event => ({
        ...event,
        enrichment: {
          hour: event.hour || 0,
          dayOfWeek: event.day_of_week || 0,
          isWeekend: event.is_weekend === 1,
          tenantTier: event.tenant_tier || 'basic'
        }
      })),
      pagination: {
        limit: parseInt(limit),
        offset: parseInt(offset),
        totalCount,
        hasNextPage: parseInt(offset) + parseInt(limit) < totalCount,
        hasPreviousPage: parseInt(offset) > 0
      },
      timestamp: new Date().toISOString()
    };

    // Cache the result
    await redis.set(cacheKey, result, 60); // 1 minute

    res.json(result);
  })
);

// Get analytics data
router.get('/:tenantId/analytics',
  param('tenantId').isString().notEmpty().withMessage('Tenant ID is required'),
  query('startDate').isISO8601().withMessage('Start date must be a valid ISO 8601 date'),
  query('endDate').isISO8601().withMessage('End date must be a valid ISO 8601 date'),
  query('groupBy').optional().isIn(['HOUR', 'DAY', 'WEEK', 'MONTH']).withMessage('GroupBy must be HOUR, DAY, WEEK, or MONTH'),
  validateRequest,
  asyncHandler(async (req, res) => {
    const { tenantId } = req.params;
    const { startDate, endDate, groupBy = 'DAY' } = req.query;
    
    logger.info(`Fetching analytics for tenant ${tenantId}`, {
      startDate,
      endDate,
      groupBy,
      traceId: req.traceId
    });

    // Validate tenant access
    if (req.tenantId !== tenantId) {
      return res.status(403).json({
        error: 'Access denied',
        message: `Access denied for tenant ${tenantId}`,
        timestamp: new Date().toISOString()
      });
    }

    const cacheKey = redis.generateCacheKey('analytics', {
      tenantId,
      startDate,
      endDate,
      groupBy
    });
    
    const cached = await redis.get(cacheKey);
    if (cached) {
      logger.debug('Cache hit for analytics', { tenantId, traceId: req.traceId });
      return res.json(cached);
    }

    const analyticsData = await clickhouse.getAnalyticsData(tenantId, new Date(startDate), new Date(endDate), groupBy);
    
    const result = {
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
      },
      timestamp: new Date().toISOString()
    };

    // Cache the result
    await redis.set(cacheKey, result, 300); // 5 minutes

    res.json(result);
  })
);

// Get real-time metrics
router.get('/:tenantId/realtime',
  param('tenantId').isString().notEmpty().withMessage('Tenant ID is required'),
  validateRequest,
  asyncHandler(async (req, res) => {
    const { tenantId } = req.params;
    
    logger.info(`Fetching real-time metrics for tenant ${tenantId}`, {
      traceId: req.traceId
    });

    // Validate tenant access
    if (req.tenantId !== tenantId) {
      return res.status(403).json({
        error: 'Access denied',
        message: `Access denied for tenant ${tenantId}`,
        timestamp: new Date().toISOString()
      });
    }

    const cacheKey = redis.generateCacheKey('realtime', { tenantId });
    const cached = await redis.get(cacheKey);
    
    if (cached) {
      logger.debug('Cache hit for real-time metrics', { tenantId, traceId: req.traceId });
      return res.json(cached);
    }

    const realtimeData = await clickhouse.getRealtimeMetrics(tenantId);
    
    const result = {
      tenantId,
      timestamp: new Date().toISOString(),
      ...realtimeData
    };

    // Cache the result for a short time
    await redis.set(cacheKey, result, 30); // 30 seconds

    res.json(result);
  })
);

// Helper function to calculate conversion rate
function calculateConversionRate(eventData) {
  if (!eventData || !eventData.userSignup || !eventData.paymentCompleted) {
    return 0;
  }
  
  const signups = eventData.userSignup.count || 0;
  const payments = eventData.paymentCompleted.count || 0;
  
  return signups > 0 ? (payments / signups) * 100 : 0;
}

module.exports = { metricsRouter: router };
