/**
 * S3 client for cold storage queries.
 */

const AWS = require('aws-sdk');
const { config } = require('../config');
const logger = require('../utils/logger');

class S3Client {
  constructor() {
    this.s3 = null;
    this.connected = false;
  }

  async connect() {
    try {
      AWS.config.update({
        accessKeyId: config.s3.accessKey,
        secretAccessKey: config.s3.secretKey,
        region: config.s3.region
      });

      this.s3 = new AWS.S3({
        endpoint: config.s3.endpoint,
        s3ForcePathStyle: true,
        signatureVersion: 'v4'
      });

      // Test connection
      await this.s3.headBucket({ Bucket: config.s3.bucket }).promise();
      this.connected = true;
      logger.info('Connected to S3/MinIO');
    } catch (error) {
      logger.error('Failed to connect to S3/MinIO:', error);
      throw error;
    }
  }

  async disconnect() {
    this.connected = false;
    logger.info('Disconnected from S3/MinIO');
  }

  async healthCheck() {
    try {
      if (!this.s3) {
        return false;
      }
      await this.s3.headBucket({ Bucket: config.s3.bucket }).promise();
      return true;
    } catch (error) {
      logger.error('S3 health check failed:', error);
      return false;
    }
  }

  // List objects with prefix
  async listObjects(prefix, maxKeys = 1000) {
    try {
      if (!this.connected) {
        await this.connect();
      }

      const params = {
        Bucket: config.s3.bucket,
        Prefix: prefix,
        MaxKeys: maxKeys
      };

      const result = await this.s3.listObjectsV2(params).promise();
      return result.Contents || [];
    } catch (error) {
      logger.error('S3 list objects error:', error);
      throw error;
    }
  }

  // Get object
  async getObject(key) {
    try {
      if (!this.connected) {
        await this.connect();
      }

      const params = {
        Bucket: config.s3.bucket,
        Key: key
      };

      const result = await this.s3.getObject(params).promise();
      return result.Body;
    } catch (error) {
      logger.error('S3 get object error:', error);
      throw error;
    }
  }

  // Get object metadata
  async getObjectMetadata(key) {
    try {
      if (!this.connected) {
        await this.connect();
      }

      const params = {
        Bucket: config.s3.bucket,
        Key: key
      };

      const result = await this.s3.headObject(params).promise();
      return result;
    } catch (error) {
      logger.error('S3 get object metadata error:', error);
      throw error;
    }
  }

  // Query events from cold storage
  async queryEventsFromColdStorage(tenantId, startDate, endDate) {
    try {
      if (!this.connected) {
        await this.connect();
      }

      const events = [];
      const start = new Date(startDate);
      const end = new Date(endDate);

      // Generate date range
      const current = new Date(start);
      while (current <= end) {
        const year = current.getFullYear();
        const month = String(current.getMonth() + 1).padStart(2, '0');
        const day = String(current.getDate()).padStart(2, '0');
        
        const prefix = `tenant=${tenantId}/year=${year}/month=${month}/day=${day}/`;
        
        try {
          const objects = await this.listObjects(prefix);
          
          for (const obj of objects) {
            if (obj.Key.endsWith('.parquet')) {
              try {
                const data = await this.getObject(obj.Key);
                // Note: In a real implementation, you would parse the Parquet data here
                // For now, we'll return a placeholder
                events.push({
                  key: obj.Key,
                  size: obj.Size,
                  lastModified: obj.LastModified,
                  // In real implementation, parse Parquet data here
                  events: []
                });
              } catch (error) {
                logger.warn(`Failed to read Parquet file ${obj.Key}:`, error);
              }
            }
          }
        } catch (error) {
          logger.warn(`Failed to list objects for prefix ${prefix}:`, error);
        }

        current.setDate(current.getDate() + 1);
      }

      return events;
    } catch (error) {
      logger.error('S3 query events error:', error);
      throw error;
    }
  }

  // Get storage statistics
  async getStorageStats() {
    try {
      if (!this.connected) {
        await this.connect();
      }

      const params = {
        Bucket: config.s3.bucket
      };

      const result = await this.s3.listObjectsV2(params).promise();
      
      let totalSize = 0;
      let objectCount = 0;
      const tenants = new Set();

      result.Contents.forEach(obj => {
        totalSize += obj.Size;
        objectCount++;
        
        // Extract tenant from key
        const tenantMatch = obj.Key.match(/tenant=([^\/]+)/);
        if (tenantMatch) {
          tenants.add(tenantMatch[1]);
        }
      });

      return {
        connected: true,
        bucket: config.s3.bucket,
        totalObjects: objectCount,
        totalSizeBytes: totalSize,
        totalSizeMB: Math.round(totalSize / (1024 * 1024) * 100) / 100,
        totalSizeGB: Math.round(totalSize / (1024 * 1024 * 1024) * 100) / 100,
        uniqueTenants: tenants.size,
        tenants: Array.from(tenants)
      };
    } catch (error) {
      logger.error('S3 storage stats error:', error);
      return {
        connected: false,
        error: error.message
      };
    }
  }

  // Get tenant storage stats
  async getTenantStorageStats(tenantId) {
    try {
      if (!this.connected) {
        await this.connect();
      }

      const prefix = `tenant=${tenantId}/`;
      const objects = await this.listObjects(prefix);

      let totalSize = 0;
      let objectCount = 0;
      const dates = new Set();

      objects.forEach(obj => {
        totalSize += obj.Size;
        objectCount++;
        
        // Extract date from key
        const dateMatch = obj.Key.match(/year=(\d{4})\/month=(\d{2})\/day=(\d{2})/);
        if (dateMatch) {
          dates.add(`${dateMatch[1]}-${dateMatch[2]}-${dateMatch[3]}`);
        }
      });

      return {
        tenantId,
        totalObjects: objectCount,
        totalSizeBytes: totalSize,
        totalSizeMB: Math.round(totalSize / (1024 * 1024) * 100) / 100,
        dateRange: {
          earliest: Math.min(...Array.from(dates)),
          latest: Math.max(...Array.from(dates)),
          totalDays: dates.size
        }
      };
    } catch (error) {
      logger.error('S3 tenant storage stats error:', error);
      throw error;
    }
  }
}

module.exports = { S3Client };
