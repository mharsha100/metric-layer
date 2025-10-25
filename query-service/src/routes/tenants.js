/**
 * Tenants API routes.
 */

const express = require('express');
const { param, validationResult } = require('express-validator');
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

// Get all tenants
router.get('/',
  asyncHandler(async (req, res) => {
    logger.info('Fetching all tenants', { traceId: req.traceId });

    const cacheKey = redis.generateCacheKey('tenants', {});
    const cached = await redis.get(cacheKey);
    
    if (cached) {
      logger.debug('Cache hit for tenants', { traceId: req.traceId });
      return res.json(cached);
    }

    const tenants = await clickhouse.getTenants();
    
    const result = tenants.map(tenant => ({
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

    // Cache the result
    await redis.set(cacheKey, result, 600); // 10 minutes

    res.json({
      tenants: result,
      count: result.length,
      timestamp: new Date().toISOString()
    });
  })
);

// Get specific tenant
router.get('/:tenantId',
  param('tenantId').isString().notEmpty().withMessage('Tenant ID is required'),
  validateRequest,
  asyncHandler(async (req, res) => {
    const { tenantId } = req.params;
    
    logger.info(`Fetching tenant ${tenantId}`, { traceId: req.traceId });

    // Validate tenant access
    if (req.tenantId !== tenantId) {
      return res.status(403).json({
        error: 'Access denied',
        message: `Access denied for tenant ${tenantId}`,
        timestamp: new Date().toISOString()
      });
    }

    const cacheKey = redis.generateCacheKey('tenant', { tenantId });
    const cached = await redis.get(cacheKey);
    
    if (cached) {
      logger.debug('Cache hit for tenant', { tenantId, traceId: req.traceId });
      return res.json(cached);
    }

    const tenant = await clickhouse.getTenantById(tenantId);
    
    if (!tenant) {
      return res.status(404).json({
        error: 'Tenant not found',
        message: `Tenant ${tenantId} not found`,
        timestamp: new Date().toISOString()
      });
    }

    const result = {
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
      },
      timestamp: new Date().toISOString()
    };

    // Cache the result
    await redis.set(cacheKey, result, 300); // 5 minutes

    res.json(result);
  })
);

// Get tenant storage stats
router.get('/:tenantId/storage',
  param('tenantId').isString().notEmpty().withMessage('Tenant ID is required'),
  validateRequest,
  asyncHandler(async (req, res) => {
    const { tenantId } = req.params;
    
    logger.info(`Fetching storage stats for tenant ${tenantId}`, { traceId: req.traceId });

    // Validate tenant access
    if (req.tenantId !== tenantId) {
      return res.status(403).json({
        error: 'Access denied',
        message: `Access denied for tenant ${tenantId}`,
        timestamp: new Date().toISOString()
      });
    }

    const cacheKey = redis.generateCacheKey('tenant-storage', { tenantId });
    const cached = await redis.get(cacheKey);
    
    if (cached) {
      logger.debug('Cache hit for tenant storage', { tenantId, traceId: req.traceId });
      return res.json(cached);
    }

    try {
      const { S3Client } = require('../clients/s3');
      const s3 = new S3Client();
      
      const storageStats = await s3.getTenantStorageStats(tenantId);
      
      const result = {
        tenantId,
        ...storageStats,
        timestamp: new Date().toISOString()
      };

      // Cache the result
      await redis.set(cacheKey, result, 600); // 10 minutes

      res.json(result);
    } catch (error) {
      logger.error('Error fetching tenant storage stats:', error);
      res.status(500).json({
        error: 'Storage stats unavailable',
        message: 'Unable to fetch storage statistics',
        timestamp: new Date().toISOString()
      });
    }
  })
);

module.exports = { tenantsRouter: router };
