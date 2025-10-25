/**
 * Request logging middleware.
 */

const { v4: uuidv4 } = require('uuid');
const logger = require('../utils/logger');

const requestLogger = (req, res, next) => {
  // Generate trace ID
  req.traceId = req.headers['x-trace-id'] || uuidv4();
  
  // Add trace ID to response headers
  res.set('X-Trace-ID', req.traceId);
  
  // Log request
  logger.info('Request received', {
    method: req.method,
    url: req.url,
    ip: req.ip,
    userAgent: req.get('User-Agent'),
    traceId: req.traceId,
    timestamp: new Date().toISOString()
  });

  // Log response when finished
  const originalSend = res.send;
  res.send = function(data) {
    logger.info('Response sent', {
      method: req.method,
      url: req.url,
      statusCode: res.statusCode,
      responseTime: Date.now() - req.startTime,
      traceId: req.traceId,
      timestamp: new Date().toISOString()
    });
    
    originalSend.call(this, data);
  };

  req.startTime = Date.now();
  next();
};

module.exports = { requestLogger };
