/**
 * Cognifyve Metric Layer - Query Service
 * 
 * Express server with GraphQL and REST API endpoints for querying analytics metrics.
 * Provides access to DAU, MRR, and other metrics from ClickHouse materialized views.
 */

const express = require('express');
const { ApolloServer } = require('apollo-server-express');
const cors = require('cors');
const helmet = require('helmet');
const compression = require('compression');
const morgan = require('morgan');
const rateLimit = require('express-rate-limit');
require('dotenv').config();

const { typeDefs, resolvers } = require('./src/graphql/schema');
const { authMiddleware } = require('./src/middleware/auth');
const { errorHandler } = require('./src/middleware/errorHandler');
const { requestLogger } = require('./src/middleware/logger');
const { healthRouter } = require('./src/routes/health');
const { metricsRouter } = require('./src/routes/metrics');
const { tenantsRouter } = require('./src/routes/tenants');
const { config } = require('./src/config');
const logger = require('./src/utils/logger');

const app = express();
const PORT = config.port || 8001;

// Security middleware
app.use(helmet({
  contentSecurityPolicy: false, // Disable for GraphQL playground
  crossOriginEmbedderPolicy: false
}));

// CORS configuration
app.use(cors({
  origin: config.corsOrigins || ['http://localhost:3000', 'http://localhost:8000'],
  credentials: true,
  methods: ['GET', 'POST', 'OPTIONS'],
  allowedHeaders: ['Content-Type', 'Authorization', 'X-Trace-ID']
}));

// Compression
app.use(compression());

// Request logging
app.use(morgan('combined', {
  stream: { write: (message) => logger.info(message.trim()) }
}));

// Rate limiting
const limiter = rateLimit({
  windowMs: 15 * 60 * 1000, // 15 minutes
  max: config.rateLimitMax || 1000, // limit each IP to 1000 requests per windowMs
  message: {
    error: 'Too many requests from this IP, please try again later.',
    retryAfter: '15 minutes'
  },
  standardHeaders: true,
  legacyHeaders: false
});
app.use(limiter);

// Body parsing
app.use(express.json({ limit: '10mb' }));
app.use(express.urlencoded({ extended: true, limit: '10mb' }));

// Request ID middleware
app.use(requestLogger);

// Health check endpoint (no auth required)
app.use('/health', healthRouter);

// Authentication middleware for protected routes
app.use(authMiddleware);

// API routes
app.use('/api/v1/metrics', metricsRouter);
app.use('/api/v1/tenants', tenantsRouter);

// GraphQL endpoint
const server = new ApolloServer({
  typeDefs,
  resolvers,
  context: ({ req }) => ({
    user: req.user,
    tenantId: req.tenantId,
    traceId: req.traceId
  }),
  introspection: config.graphqlIntrospection || true,
  playground: config.graphqlPlayground || true,
  formatError: (error) => {
    logger.error('GraphQL Error:', error);
    return {
      message: error.message,
      code: error.extensions?.code || 'INTERNAL_ERROR',
      traceId: error.extensions?.traceId
    };
  }
});

// Start server
async function startServer() {
  try {
    await server.start();
    server.applyMiddleware({ 
      app, 
      path: '/graphql',
      cors: false // CORS already handled by Express middleware
    });

    app.listen(PORT, () => {
      logger.info(`🚀 Query Service started on port ${PORT}`);
      logger.info(`📊 GraphQL endpoint: http://localhost:${PORT}/graphql`);
      logger.info(`🔍 REST API: http://localhost:${PORT}/api/v1`);
      logger.info(`❤️  Health check: http://localhost:${PORT}/health`);
    });

  } catch (error) {
    logger.error('Failed to start server:', error);
    process.exit(1);
  }
}

// Error handling
app.use(errorHandler);

// Graceful shutdown
process.on('SIGTERM', () => {
  logger.info('SIGTERM received, shutting down gracefully');
  process.exit(0);
});

process.on('SIGINT', () => {
  logger.info('SIGINT received, shutting down gracefully');
  process.exit(0);
});

// Start the server
startServer();

module.exports = app;
