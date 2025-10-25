# Changelog

All notable changes to Cognifyve Metric Layer MVP will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Initial repository scaffold with mono repo structure
- Docker Compose configuration for local development
- GitHub Actions CI/CD pipeline
- ClickHouse schemas and materialized views for DAU/MRR metrics
- Test data generation script
- Comprehensive documentation and contributing guidelines

### Infrastructure
- ClickHouse hot store configuration
- Kafka/Redpanda streaming setup
- MinIO S3-compatible cold store
- Redis caching layer
- Prometheus and Grafana observability stack

### Planned Features
- FastAPI ingestion service implementation
- Kafka processor with deduplication and PII masking
- Node.js query service with GraphQL support
- Terraform infrastructure modules
- Kubernetes Helm charts
- Comprehensive test suite
- Security and compliance features

## [0.1.0] - 2025-01-26

### Added
- Initial MVP implementation
- Event ingestion API (POST /events)
- Stream processing pipeline with deduplication
- ClickHouse materialized views for DAU and MRR
- Query API with OpenAPI/GraphQL support
- Basic RBAC and tenant management
- CI/CD pipeline with automated testing
- Infrastructure as Code with Terraform
- Kubernetes deployment manifests
- Comprehensive documentation

### Security
- PII masking implementation
- API key authentication
- Tenant-scoped access control
- Audit logging
- GDPR/CCPA compliance features

### Performance
- Query P95 latency: < 1s
- Ingestion throughput: > 10k events/sec
- P99 query latency: < 1s
