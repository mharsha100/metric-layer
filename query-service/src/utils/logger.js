/**
 * Winston logger configuration.
 */

const winston = require('winston');
const { config } = require('../config');

// Create logger instance
const logger = winston.createLogger({
  level: config.logging.level,
  format: winston.format.combine(
    winston.format.timestamp(),
    winston.format.errors({ stack: true }),
    winston.format.json()
  ),
  defaultMeta: { service: 'query-service' },
  transports: []
});

// Console transport
if (config.logging.enableConsole) {
  logger.add(new winston.transports.Console({
    format: winston.format.combine(
      winston.format.colorize(),
      winston.format.simple()
    )
  }));
}

// File transport
if (config.logging.enableFile) {
  logger.add(new winston.transports.File({
    filename: config.logging.logFile,
    maxsize: 5242880, // 5MB
    maxFiles: 5
  }));
}

// Handle uncaught exceptions
logger.exceptions.handle(
  new winston.transports.Console({
    format: winston.format.simple()
  })
);

// Handle unhandled promise rejections
logger.rejections.handle(
  new winston.transports.Console({
    format: winston.format.simple()
  })
);

module.exports = logger;
