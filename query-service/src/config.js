/**
 * Configuration management for the query service.
 */

const config = {
  // Server configuration
  port: process.env.PORT || 8001,
  host: process.env.HOST || '0.0.0.0',
  nodeEnv: process.env.NODE_ENV || 'development',
  
  // ClickHouse configuration
  clickhouse: {
    host: process.env.CLICKHOUSE_HOST || 'localhost',
    port: parseInt(process.env.CLICKHOUSE_PORT) || 8123,
    database: process.env.CLICKHOUSE_DATABASE || 'metrics',
    user: process.env.CLICKHOUSE_USER || 'default',
    password: process.env.CLICKHOUSE_PASSWORD || '',
    secure: process.env.CLICKHOUSE_SECURE === 'true',
    connectTimeout: parseInt(process.env.CLICKHOUSE_CONNECT_TIMEOUT) || 10000,
    sendReceiveTimeout: parseInt(process.env.CLICKHOUSE_SEND_RECEIVE_TIMEOUT) || 30000
  },
  
  // Redis configuration
  redis: {
    url: process.env.REDIS_URL || 'redis://localhost:6379/0',
    password: process.env.REDIS_PASSWORD || '',
    db: parseInt(process.env.REDIS_DB) || 0
  },
  
  // S3/MinIO configuration
  s3: {
    endpoint: process.env.S3_ENDPOINT || 'http://localhost:9000',
    accessKey: process.env.S3_ACCESS_KEY || 'minioadmin',
    secretKey: process.env.S3_SECRET_KEY || 'minioadmin123',
    bucket: process.env.S3_BUCKET || 'cold-store',
    region: process.env.S3_REGION || 'us-east-1',
    secure: process.env.S3_SECURE === 'true'
  },
  
  // Authentication
  auth: {
    jwtSecret: process.env.JWT_SECRET || 'your-secret-key-change-in-production',
    jwtExpiresIn: process.env.JWT_EXPIRES_IN || '1h',
    apiKeyHeader: process.env.API_KEY_HEADER || 'x-api-key',
    allowedApiKeys: process.env.ALLOWED_API_KEYS ? 
      process.env.ALLOWED_API_KEYS.split(',') : [
        'ck_test_key_tenant_a_12345678901234567890',
        'ck_test_key_tenant_b_12345678901234567890',
        'ck_test_key_tenant_c_12345678901234567890'
      ]
  },
  
  // API configuration
  api: {
    version: 'v1',
    basePath: '/api/v1',
    corsOrigins: process.env.CORS_ORIGINS ? 
      process.env.CORS_ORIGINS.split(',') : ['http://localhost:3000', 'http://localhost:8000'],
    rateLimitMax: parseInt(process.env.RATE_LIMIT_MAX) || 1000,
    rateLimitWindow: parseInt(process.env.RATE_LIMIT_WINDOW) || 900000 // 15 minutes
  },
  
  // GraphQL configuration
  graphql: {
    introspection: process.env.GRAPHQL_INTROSPECTION !== 'false',
    playground: process.env.GRAPHQL_PLAYGROUND !== 'false',
    tracing: process.env.GRAPHQL_TRACING === 'true',
    cacheControl: process.env.GRAPHQL_CACHE_CONTROL === 'true'
  },
  
  // Logging configuration
  logging: {
    level: process.env.LOG_LEVEL || 'info',
    format: process.env.LOG_FORMAT || 'json',
    enableConsole: process.env.LOG_ENABLE_CONSOLE !== 'false',
    enableFile: process.env.LOG_ENABLE_FILE === 'true',
    logFile: process.env.LOG_FILE || 'logs/query-service.log'
  },
  
  // Metrics configuration
  metrics: {
    enableMetrics: process.env.ENABLE_METRICS !== 'false',
    metricsPort: parseInt(process.env.METRICS_PORT) || 9091,
    collectDefaultMetrics: process.env.COLLECT_DEFAULT_METRICS !== 'false'
  },
  
  // Cache configuration
  cache: {
    enabled: process.env.CACHE_ENABLED !== 'false',
    ttl: parseInt(process.env.CACHE_TTL) || 300, // 5 minutes
    maxSize: parseInt(process.env.CACHE_MAX_SIZE) || 1000
  },
  
  // Query configuration
  query: {
    maxResults: parseInt(process.env.MAX_QUERY_RESULTS) || 10000,
    defaultLimit: parseInt(process.env.DEFAULT_QUERY_LIMIT) || 100,
    maxDateRange: parseInt(process.env.MAX_DATE_RANGE_DAYS) || 365,
    enableColdStorage: process.env.ENABLE_COLD_STORAGE !== 'false'
  },
  
  // Feature flags
  features: {
    enableGraphQL: process.env.ENABLE_GRAPHQL !== 'false',
    enableREST: process.env.ENABLE_REST !== 'false',
    enableColdStorage: process.env.ENABLE_COLD_STORAGE !== 'false',
    enableRealTimeMetrics: process.env.ENABLE_REAL_TIME_METRICS !== 'false'
  }
};

// Validation
function validateConfig() {
  const required = [
    'clickhouse.host',
    'clickhouse.port',
    'auth.jwtSecret'
  ];
  
  const missing = required.filter(key => {
    const value = key.split('.').reduce((obj, k) => obj?.[k], config);
    return value === undefined || value === null || value === '';
  });
  
  if (missing.length > 0) {
    throw new Error(`Missing required configuration: ${missing.join(', ')}`);
  }
}

// Validate configuration on startup
if (config.nodeEnv === 'production') {
  validateConfig();
}

module.exports = { config };
