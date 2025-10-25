/**
 * Health check routes.
 */

const express = require('express');
const { ClickHouseClient } = require('../clients/clickhouse');
const { RedisClient } = require('../clients/redis');
const { S3Client } = require('../clients/s3');
const logger = require('../utils/logger');

const router = express.Router();

// Health check endpoint
router.get('/', async (req, res) => {
  try {
    const startTime = Date.now();
    
    // Check dependencies
    const clickhouse = new ClickHouseClient();
    const redis = new RedisClient();
    const s3 = new S3Client();
    
    const [clickhouseStatus, redisStatus, s3Status] = await Promise.all([
      clickhouse.healthCheck(),
      redis.healthCheck(),
      s3.healthCheck()
    ]);
    
    const responseTime = Date.now() - startTime;
    
    const health = {
      status: 'healthy',
      timestamp: new Date().toISOString(),
      service: 'query-service',
      version: '0.1.0',
      uptime: process.uptime(),
      responseTime: responseTime,
      dependencies: {
        clickhouse: {
          status: clickhouseStatus ? 'healthy' : 'unhealthy',
          responseTime: clickhouseStatus ? responseTime : null
        },
        redis: {
          status: redisStatus ? 'healthy' : 'unhealthy',
          responseTime: redisStatus ? responseTime : null
        },
        s3: {
          status: s3Status ? 'healthy' : 'unhealthy',
          responseTime: s3Status ? responseTime : null
        }
      }
    };
    
    // Determine overall status
    const allHealthy = clickhouseStatus && redisStatus && s3Status;
    health.status = allHealthy ? 'healthy' : 'degraded';
    
    const statusCode = allHealthy ? 200 : 503;
    
    res.status(statusCode).json(health);
    
  } catch (error) {
    logger.error('Health check failed:', error);
    
    res.status(503).json({
      status: 'unhealthy',
      timestamp: new Date().toISOString(),
      service: 'query-service',
      version: '0.1.0',
      uptime: process.uptime(),
      error: error.message
    });
  }
});

// Readiness check (for Kubernetes)
router.get('/ready', async (req, res) => {
  try {
    const clickhouse = new ClickHouseClient();
    const redis = new RedisClient();
    
    const [clickhouseStatus, redisStatus] = await Promise.all([
      clickhouse.healthCheck(),
      redis.healthCheck()
    ]);
    
    if (clickhouseStatus && redisStatus) {
      res.status(200).json({ status: 'ready' });
    } else {
      res.status(503).json({ status: 'not ready' });
    }
  } catch (error) {
    logger.error('Readiness check failed:', error);
    res.status(503).json({ status: 'not ready', error: error.message });
  }
});

// Liveness check (for Kubernetes)
router.get('/live', (req, res) => {
  res.status(200).json({ 
    status: 'alive',
    uptime: process.uptime(),
    timestamp: new Date().toISOString()
  });
});

module.exports = { healthRouter: router };
