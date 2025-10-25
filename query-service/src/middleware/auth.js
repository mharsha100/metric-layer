/**
 * Authentication middleware for API key validation.
 */

const { config } = require('../config');
const logger = require('../utils/logger');

const authMiddleware = (req, res, next) => {
  try {
    // Skip auth for health check
    if (req.path === '/health') {
      return next();
    }

    // Get API key from header
    const apiKey = req.headers['x-api-key'] || req.headers['authorization']?.replace('Bearer ', '');
    
    if (!apiKey) {
      return res.status(401).json({
        error: 'API key required',
        message: 'Please provide an API key in the X-API-Key header or Authorization header',
        timestamp: new Date().toISOString()
      });
    }

    // Validate API key
    if (!config.auth.allowedApiKeys.includes(apiKey)) {
      logger.warn('Invalid API key attempted:', { 
        apiKey: apiKey.substring(0, 8) + '...',
        ip: req.ip,
        userAgent: req.get('User-Agent')
      });
      
      return res.status(401).json({
        error: 'Invalid API key',
        message: 'The provided API key is not valid',
        timestamp: new Date().toISOString()
      });
    }

    // Extract tenant ID from API key (simplified for MVP)
    const tenantId = extractTenantFromApiKey(apiKey);
    
    // Add user info to request
    req.user = {
      apiKey: apiKey.substring(0, 8) + '...', // Partial key for logging
      tenantId: tenantId,
      permissions: ['read'] // Default permissions for MVP
    };
    
    req.tenantId = tenantId;

    logger.debug('API key validated successfully', { 
      tenantId,
      traceId: req.traceId 
    });

    next();
  } catch (error) {
    logger.error('Authentication middleware error:', error);
    return res.status(500).json({
      error: 'Authentication error',
      message: 'An error occurred during authentication',
      timestamp: new Date().toISOString()
    });
  }
};

// Helper function to extract tenant from API key
function extractTenantFromApiKey(apiKey) {
  // For MVP, use simple mapping
  // In production, this would query a proper auth service
  const tenantMapping = {
    'ck_test_key_tenant_a_12345678901234567890': 'tenant-A',
    'ck_test_key_tenant_b_12345678901234567890': 'tenant-B',
    'ck_test_key_tenant_c_12345678901234567890': 'tenant-C'
  };
  
  return tenantMapping[apiKey] || 'unknown';
}

// Middleware to validate tenant access for specific routes
const validateTenantAccess = (req, res, next) => {
  try {
    const requestedTenantId = req.params.tenantId || req.query.tenantId;
    const userTenantId = req.tenantId;

    if (requestedTenantId && requestedTenantId !== userTenantId) {
      logger.warn('Tenant access denied', {
        requestedTenantId,
        userTenantId,
        traceId: req.traceId
      });
      
      return res.status(403).json({
        error: 'Access denied',
        message: `Access denied for tenant ${requestedTenantId}`,
        timestamp: new Date().toISOString()
      });
    }

    next();
  } catch (error) {
    logger.error('Tenant validation error:', error);
    return res.status(500).json({
      error: 'Tenant validation error',
      message: 'An error occurred during tenant validation',
      timestamp: new Date().toISOString()
    });
  }
};

module.exports = {
  authMiddleware,
  validateTenantAccess
};
