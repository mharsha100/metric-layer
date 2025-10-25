/**
 * Redis client for caching and session management.
 */

const redis = require('redis');
const { config } = require('../config');
const logger = require('../utils/logger');

class RedisClient {
  constructor() {
    this.client = null;
    this.connected = false;
  }

  async connect() {
    try {
      this.client = redis.createClient({
        url: config.redis.url,
        password: config.redis.password,
        database: config.redis.db
      });

      this.client.on('error', (err) => {
        logger.error('Redis Client Error:', err);
      });

      this.client.on('connect', () => {
        logger.info('Redis client connected');
      });

      await this.client.connect();
      this.connected = true;
      logger.info('Connected to Redis');
    } catch (error) {
      logger.error('Failed to connect to Redis:', error);
      throw error;
    }
  }

  async disconnect() {
    if (this.client) {
      await this.client.quit();
      this.connected = false;
      logger.info('Disconnected from Redis');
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
      logger.error('Redis health check failed:', error);
      return false;
    }
  }

  // Cache operations
  async get(key) {
    try {
      if (!this.connected) {
        await this.connect();
      }
      const value = await this.client.get(key);
      return value ? JSON.parse(value) : null;
    } catch (error) {
      logger.error('Redis GET error:', error);
      return null;
    }
  }

  async set(key, value, ttl = config.cache.ttl) {
    try {
      if (!this.connected) {
        await this.connect();
      }
      await this.client.setEx(key, ttl, JSON.stringify(value));
      return true;
    } catch (error) {
      logger.error('Redis SET error:', error);
      return false;
    }
  }

  async del(key) {
    try {
      if (!this.connected) {
        await this.connect();
      }
      await this.client.del(key);
      return true;
    } catch (error) {
      logger.error('Redis DEL error:', error);
      return false;
    }
  }

  async exists(key) {
    try {
      if (!this.connected) {
        await this.connect();
      }
      const result = await this.client.exists(key);
      return result === 1;
    } catch (error) {
      logger.error('Redis EXISTS error:', error);
      return false;
    }
  }

  // Cache with automatic key generation
  async cacheQuery(queryKey, queryFn, ttl = config.cache.ttl) {
    try {
      const cached = await this.get(queryKey);
      if (cached) {
        logger.debug('Cache hit for key:', queryKey);
        return cached;
      }

      logger.debug('Cache miss for key:', queryKey);
      const result = await queryFn();
      await this.set(queryKey, result, ttl);
      return result;
    } catch (error) {
      logger.error('Cache query error:', error);
      // Fallback to direct query if cache fails
      return await queryFn();
    }
  }

  // Generate cache key
  generateCacheKey(prefix, params) {
    const paramString = Object.keys(params)
      .sort()
      .map(key => `${key}:${params[key]}`)
      .join('|');
    return `${prefix}:${paramString}`;
  }

  // Clear cache by pattern
  async clearCache(pattern) {
    try {
      if (!this.connected) {
        await this.connect();
      }
      const keys = await this.client.keys(pattern);
      if (keys.length > 0) {
        await this.client.del(keys);
        logger.info(`Cleared ${keys.length} cache keys matching pattern: ${pattern}`);
      }
      return keys.length;
    } catch (error) {
      logger.error('Clear cache error:', error);
      return 0;
    }
  }

  // Get cache statistics
  async getStats() {
    try {
      if (!this.connected) {
        await this.connect();
      }
      
      const info = await this.client.info('memory');
      const keyspace = await this.client.info('keyspace');
      
      return {
        connected: true,
        memory: info,
        keyspace: keyspace,
        uptime: await this.client.info('server').then(info => info.split('\r\n').find(line => line.startsWith('uptime_in_seconds'))?.split(':')[1] || '0')
      };
    } catch (error) {
      logger.error('Redis stats error:', error);
      return {
        connected: false,
        error: error.message
      };
    }
  }
}

module.exports = { RedisClient };
