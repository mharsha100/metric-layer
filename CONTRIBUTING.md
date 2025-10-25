# Contributing to Cognifyve Metric Layer

Thank you for your interest in contributing to Cognifyve Metric Layer! This document provides guidelines for contributing to the project.

## Development Setup

### Prerequisites
- Docker & Docker Compose
- Python 3.11+
- Node.js 18+
- Git

### Local Development

1. **Clone the repository**
   ```bash
   git clone <repo-url>
   cd metriclayer-mvp
   ```

2. **Start development environment**
   ```bash
   make dev-setup
   make up
   ```

3. **Verify services are running**
   ```bash
   make health-check
   ```

## Code Style Guidelines

### Python (FastAPI Services)
- Follow PEP 8 style guidelines
- Use Black for code formatting
- Use isort for import sorting
- Maximum line length: 88 characters
- Use type hints for all function parameters and return values

### Node.js (Query Service)
- Use ESLint configuration provided
- Use Prettier for code formatting
- Follow async/await patterns over callbacks
- Use TypeScript for type safety

### General Guidelines
- Write comprehensive unit tests for all new functionality
- Include integration tests for API endpoints
- Update documentation for any API changes
- Use meaningful commit messages following conventional commits

## Testing

### Running Tests
```bash
# All tests
make test

# Unit tests only
make test-unit

# Integration tests
make test-integration

# Contract tests
make test-contracts
```

### Test Requirements
- Unit tests must have >90% code coverage
- Integration tests must cover critical user flows
- Contract tests must validate API specifications
- All tests must pass before merging

## Pull Request Process

### Branch Naming
- Feature branches: `feature/description`
- Bug fixes: `fix/description`
- Documentation: `docs/description`
- Cursor-generated: `cursor/mvp/milestone`

### PR Requirements
1. All tests must pass
2. Code must be properly formatted
3. Documentation must be updated
4. PR description must include:
   - Summary of changes
   - Testing instructions
   - Breaking changes (if any)

### Review Process
1. Automated checks must pass
2. At least one code review required
3. Security scan must pass
4. Performance impact assessment

## Architecture Guidelines

### Service Design
- Each service should be independently deployable
- Use dependency injection for testability
- Implement proper error handling and logging
- Follow OpenAPI 3.0 specifications

### Data Flow
1. **Ingestion**: Events → Kafka → Processor → ClickHouse
2. **Query**: Query Service → ClickHouse/MinIO → Response
3. **Cold Storage**: Processor → MinIO (S3-compatible)

### Security
- All APIs must implement proper authentication
- PII data must be masked/hashed
- Audit logs must be maintained
- Follow GDPR/CCPA compliance requirements

## Performance Guidelines

### Targets
- Query P95 latency: < 1s
- Ingestion throughput: > 10k events/sec
- P99 query latency: < 1s

### Monitoring
- Use OpenTelemetry for observability
- Export metrics to Prometheus
- Implement health checks for all services
- Monitor resource usage and performance

## Documentation

### Required Documentation
- API specifications (OpenAPI YAML)
- Database schemas and migrations
- Infrastructure setup instructions
- Deployment guides
- Troubleshooting guides

### Documentation Standards
- Use clear, concise language
- Include code examples
- Provide step-by-step instructions
- Keep documentation up-to-date

## Release Process

### Versioning
- Follow semantic versioning (SemVer)
- Major version: Breaking changes
- Minor version: New features
- Patch version: Bug fixes

### Release Checklist
1. Update version numbers
2. Update CHANGELOG.md
3. Run full test suite
4. Security scan
5. Performance testing
6. Documentation review
7. Create release tag

## Getting Help

### Resources
- README.md for quick start
- API documentation in `/docs`
- Architecture diagrams in `/docs/architecture`
- Troubleshooting guide in `/docs/troubleshooting`

### Support
- Create GitHub issues for bugs
- Use discussions for questions
- Contact team for security issues

## Code of Conduct

### Expectations
- Be respectful and inclusive
- Provide constructive feedback
- Help others learn and grow
- Follow project guidelines

### Reporting Issues
- Report violations to project maintainers
- Provide specific examples
- Maintain confidentiality when appropriate

## License

By contributing to this project, you agree that your contributions will be licensed under the same license as the project.
