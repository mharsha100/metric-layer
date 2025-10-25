/**
 * Unit tests for the query service.
 */

const request = require('supertest');
const express = require('express');
const { ClickHouseClient } = require('../src/clients/clickhouse');
const { RedisClient } = require('../src/clients/redis');
const { S3Client } = require('../src/clients/s3');

// Mock the clients
jest.mock('../src/clients/clickhouse');
jest.mock('../src/clients/redis');
jest.mock('../src/clients/s3');

describe('Query Service', () => {
  let app;
  let mockClickHouse;
  let mockRedis;
  let mockS3;

  beforeEach(() => {
    // Reset mocks
    jest.clearAllMocks();
    
    // Create mock instances
    mockClickHouse = {
      healthCheck: jest.fn().mockResolvedValue(true),
      getDAUMetrics: jest.fn(),
      getMRRMetrics: jest.fn(),
      getEventTypeMetrics: jest.fn(),
      getPerformanceMetrics: jest.fn(),
      getDAUForDate: jest.fn(),
      getMRRForMonth: jest.fn(),
      getEvents: jest.fn(),
      getEventsCount: jest.fn(),
      getTenants: jest.fn(),
      getTenantById: jest.fn(),
      getAnalyticsData: jest.fn(),
      getRealtimeMetrics: jest.fn()
    };

    mockRedis = {
      healthCheck: jest.fn().mockResolvedValue(true),
      get: jest.fn(),
      set: jest.fn(),
      generateCacheKey: jest.fn()
    };

    mockS3 = {
      healthCheck: jest.fn().mockResolvedValue(true),
      getTenantStorageStats: jest.fn()
    };

    // Set up mocks
    ClickHouseClient.mockImplementation(() => mockClickHouse);
    RedisClient.mockImplementation(() => mockRedis);
    S3Client.mockImplementation(() => mockS3);

    // Create app
    app = require('../src/index');
  });

  describe('Health Endpoints', () => {
    test('GET /health should return healthy status', async () => {
      const response = await request(app)
        .get('/health')
        .expect(200);

      expect(response.body).toMatchObject({
        status: 'healthy',
        service: 'query-service',
        version: '0.1.0'
      });
      expect(response.body.dependencies).toHaveProperty('clickhouse');
      expect(response.body.dependencies).toHaveProperty('redis');
      expect(response.body.dependencies).toHaveProperty('s3');
    });

    test('GET /health/ready should return ready status', async () => {
      const response = await request(app)
        .get('/health/ready')
        .expect(200);

      expect(response.body).toEqual({ status: 'ready' });
    });

    test('GET /health/live should return alive status', async () => {
      const response = await request(app)
        .get('/health/live')
        .expect(200);

      expect(response.body).toMatchObject({
        status: 'alive'
      });
      expect(response.body).toHaveProperty('uptime');
    });
  });

  describe('Authentication', () => {
    test('should require API key for protected routes', async () => {
      await request(app)
        .get('/api/v1/metrics/tenant-A')
        .expect(401);
    });

    test('should accept valid API key', async () => {
      mockClickHouse.getDAUMetrics.mockResolvedValue([]);
      mockClickHouse.getMRRMetrics.mockResolvedValue([]);
      mockClickHouse.getEventTypeMetrics.mockResolvedValue({});
      mockClickHouse.getPerformanceMetrics.mockResolvedValue({});

      await request(app)
        .get('/api/v1/metrics/tenant-A?startDate=2025-01-01T00:00:00Z&endDate=2025-01-02T00:00:00Z')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(200);
    });

    test('should reject invalid API key', async () => {
      await request(app)
        .get('/api/v1/metrics/tenant-A')
        .set('X-API-Key', 'invalid-key')
        .expect(401);
    });

    test('should deny access to other tenants', async () => {
      await request(app)
        .get('/api/v1/metrics/tenant-B')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(403);
    });
  });

  describe('Metrics API', () => {
    beforeEach(() => {
      mockClickHouse.getDAUMetrics.mockResolvedValue([
        {
          tenantId: 'tenant-A',
          date: new Date('2025-01-01'),
          activeUsers: 100,
          newUsers: 10,
          returningUsers: 90,
          sessions: 150,
          avgSessionDuration: 1800
        }
      ]);

      mockClickHouse.getMRRMetrics.mockResolvedValue([
        {
          tenantId: 'tenant-A',
          yearMonth: '2025-01',
          totalRevenue: 1000,
          monthlyRevenue: 1000,
          yearlyRevenue: 1000,
          payingUsers: 50,
          avgRevenuePerUser: 20,
          subscriptionBreakdown: []
        }
      ]);

      mockClickHouse.getEventTypeMetrics.mockResolvedValue({
        userSignup: { count: 10, uniqueUsers: 10, conversionRate: 0, avgValue: 0 },
        userActive: { count: 100, uniqueUsers: 50, conversionRate: 0, avgValue: 0 },
        paymentCompleted: { count: 5, uniqueUsers: 5, conversionRate: 50, avgValue: 200 },
        onboardingCompleted: { count: 8, uniqueUsers: 8, conversionRate: 0, avgValue: 0 }
      });

      mockClickHouse.getPerformanceMetrics.mockResolvedValue({
        avgResponseTime: 100,
        p95ResponseTime: 200,
        errorRate: 0.01,
        throughput: 10
      });

      mockRedis.get.mockResolvedValue(null); // Cache miss
      mockRedis.set.mockResolvedValue(true);
      mockRedis.generateCacheKey.mockReturnValue('cache-key');
    });

    test('GET /api/v1/metrics/:tenantId should return metrics', async () => {
      const response = await request(app)
        .get('/api/v1/metrics/tenant-A?startDate=2025-01-01T00:00:00Z&endDate=2025-01-02T00:00:00Z')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(200);

      expect(response.body).toMatchObject({
        tenantId: 'tenant-A',
        period: {
          startDate: '2025-01-01T00:00:00.000Z',
          endDate: '2025-01-02T00:00:00.000Z'
        },
        summary: {
          totalEvents: 150,
          uniqueUsers: 100,
          totalRevenue: 1000,
          conversionRate: 50
        }
      });

      expect(response.body).toHaveProperty('dau');
      expect(response.body).toHaveProperty('mrr');
      expect(response.body).toHaveProperty('events');
      expect(response.body).toHaveProperty('performance');
    });

    test('GET /api/v1/metrics/:tenantId/dau/:date should return DAU', async () => {
      mockClickHouse.getDAUForDate.mockResolvedValue({
        tenantId: 'tenant-A',
        date: new Date('2025-01-01'),
        activeUsers: 100,
        newUsers: 10,
        returningUsers: 90,
        sessions: 150,
        avgSessionDuration: 1800
      });

      const response = await request(app)
        .get('/api/v1/metrics/tenant-A/dau/2025-01-01T00:00:00Z')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(200);

      expect(response.body).toMatchObject({
        tenantId: 'tenant-A',
        activeUsers: 100,
        newUsers: 10,
        returningUsers: 90,
        sessions: 150,
        avgSessionDuration: 1800
      });
    });

    test('GET /api/v1/metrics/:tenantId/mrr/:yearMonth should return MRR', async () => {
      mockClickHouse.getMRRForMonth.mockResolvedValue({
        tenantId: 'tenant-A',
        yearMonth: '2025-01',
        totalRevenue: 1000,
        monthlyRevenue: 1000,
        yearlyRevenue: 1000,
        payingUsers: 50,
        avgRevenuePerUser: 20,
        subscriptionBreakdown: []
      });

      const response = await request(app)
        .get('/api/v1/metrics/tenant-A/mrr/2025-01')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(200);

      expect(response.body).toMatchObject({
        tenantId: 'tenant-A',
        yearMonth: '2025-01',
        totalRevenue: 1000,
        payingUsers: 50,
        avgRevenuePerUser: 20
      });
    });

    test('GET /api/v1/metrics/:tenantId/events should return events', async () => {
      mockClickHouse.getEvents.mockResolvedValue([
        {
          event_id: 'test-1',
          tenant_id: 'tenant-A',
          timestamp: new Date('2025-01-01T10:00:00Z'),
          event_type: 'user_signup',
          identity: { user_id: 'u-123' },
          properties: { plan: 'premium' },
          hour: 10,
          day_of_week: 1,
          is_weekend: 0,
          tenant_tier: 'premium'
        }
      ]);

      mockClickHouse.getEventsCount.mockResolvedValue(1);

      const response = await request(app)
        .get('/api/v1/metrics/tenant-A/events?startDate=2025-01-01T00:00:00Z&endDate=2025-01-02T00:00:00Z')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(200);

      expect(response.body).toMatchObject({
        tenantId: 'tenant-A',
        events: expect.arrayContaining([
          expect.objectContaining({
            event_id: 'test-1',
            event_type: 'user_signup',
            enrichment: {
              hour: 10,
              dayOfWeek: 1,
              isWeekend: false,
              tenantTier: 'premium'
            }
          })
        ]),
        pagination: {
          limit: 100,
          offset: 0,
          totalCount: 1,
          hasNextPage: false,
          hasPreviousPage: false
        }
      });
    });
  });

  describe('Tenants API', () => {
    beforeEach(() => {
      mockClickHouse.getTenants.mockResolvedValue([
        {
          tenant_id: 'tenant-A',
          tenant_tier: 'premium',
          created_at: new Date('2025-01-01'),
          last_active: new Date('2025-01-02'),
          total_events: 1000,
          active_users: 100,
          total_revenue: 5000,
          avg_session_duration: 1800
        }
      ]);

      mockClickHouse.getTenantById.mockResolvedValue({
        tenant_id: 'tenant-A',
        tenant_tier: 'premium',
        created_at: new Date('2025-01-01'),
        last_active: new Date('2025-01-02'),
        total_events: 1000,
        active_users: 100,
        total_revenue: 5000,
        avg_session_duration: 1800
      });

      mockRedis.get.mockResolvedValue(null);
      mockRedis.set.mockResolvedValue(true);
      mockRedis.generateCacheKey.mockReturnValue('cache-key');
    });

    test('GET /api/v1/tenants should return all tenants', async () => {
      const response = await request(app)
        .get('/api/v1/tenants')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(200);

      expect(response.body).toMatchObject({
        tenants: expect.arrayContaining([
          expect.objectContaining({
            id: 'tenant-A',
            tier: 'premium',
            metrics: {
              totalEvents: 1000,
              activeUsers: 100,
              totalRevenue: 5000,
              avgSessionDuration: 1800
            }
          })
        ]),
        count: 1
      });
    });

    test('GET /api/v1/tenants/:tenantId should return specific tenant', async () => {
      const response = await request(app)
        .get('/api/v1/tenants/tenant-A')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(200);

      expect(response.body).toMatchObject({
        id: 'tenant-A',
        tier: 'premium',
        metrics: {
          totalEvents: 1000,
          activeUsers: 100,
          totalRevenue: 5000,
          avgSessionDuration: 1800
        }
      });
    });

    test('GET /api/v1/tenants/:tenantId should return 404 for non-existent tenant', async () => {
      mockClickHouse.getTenantById.mockResolvedValue(null);

      await request(app)
        .get('/api/v1/tenants/non-existent')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(404);
    });
  });

  describe('Caching', () => {
    test('should use cache when available', async () => {
      const cachedData = {
        tenantId: 'tenant-A',
        period: { startDate: '2025-01-01T00:00:00Z', endDate: '2025-01-02T00:00:00Z' },
        summary: { totalEvents: 100, uniqueUsers: 50, totalRevenue: 1000, conversionRate: 10 },
        dau: [],
        mrr: [],
        events: {},
        performance: {},
        timestamp: new Date().toISOString()
      };

      mockRedis.get.mockResolvedValue(cachedData);

      const response = await request(app)
        .get('/api/v1/metrics/tenant-A?startDate=2025-01-01T00:00:00Z&endDate=2025-01-02T00:00:00Z')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(200);

      expect(response.body).toEqual(cachedData);
      expect(mockClickHouse.getDAUMetrics).not.toHaveBeenCalled();
    });
  });

  describe('Error Handling', () => {
    test('should handle ClickHouse errors gracefully', async () => {
      mockClickHouse.getDAUMetrics.mockRejectedValue(new Error('ClickHouse connection failed'));
      mockRedis.get.mockResolvedValue(null);

      await request(app)
        .get('/api/v1/metrics/tenant-A?startDate=2025-01-01T00:00:00Z&endDate=2025-01-02T00:00:00Z')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(500);
    });

    test('should validate request parameters', async () => {
      await request(app)
        .get('/api/v1/metrics/tenant-A')
        .set('X-API-Key', 'ck_test_key_tenant_a_12345678901234567890')
        .expect(400);
    });
  });
});
