# Cognifyve: Metric Layer MVP

Universal Analytics API for Startups - Production-grade MVP implementation.

## Architecture Overview

This MVP implements a complete analytics pipeline with:

- **Hot Store**: ClickHouse with materialized views for real-time metrics (DAU, MRR)
- **Cold Store**: S3 + Parquet for long-term data retention
- **Streaming**: Kafka/Redpanda for event processing with deduplication
- **APIs**: FastAPI ingestion + OpenAPI/GraphQL query services
- **Infrastructure**: Terraform + Kubernetes with comprehensive CI/CD

## Quick Start

### Prerequisites
- Docker & Docker Compose
- Python 3.11+
- Node.js 18+ (for query service)
- kubectl (for K8s deployment)

### Local Development

```bash
# Clone and start all services
git clone <repo-url>
cd metriclayer-mvp
docker-compose up -d

# Verify services are running
docker-compose ps

# Run tests
make test

# Generate sample events
python scripts/generate_test_events.py --count 500 --tenants A,B,C
```

### Services

- **Ingestion Service** (Port 8000): POST /events endpoint with validation
- **Processor Service**: Kafka consumer with deduplication and PII masking
- **Query Service** (Port 8001): Metrics API with OpenAPI/GraphQL
- **ClickHouse** (Port 8123): Hot store with materialized views
- **Kafka/Redpanda** (Port 9092): Event streaming
- **MinIO** (Port 9000): S3-compatible cold store

## API Usage

### Ingest Events
```bash
curl -X POST http://localhost:8000/events \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{
    "event_id": "uuid-v4",
    "tenant_id": "tenant-001", 
    "timestamp": "2025-01-02T16:00:00Z",
    "event_type": "user_signup",
    "identity": {"user_id": "u-123", "email": "alice@example.com"},
    "properties": {"plan": "premium", "amount": 100}
  }'
```

### Query Metrics
```bash
curl "http://localhost:8001/metrics/dau/query?start_time=2025-01-01&end_time=2025-01-02&tenant_id=tenant-001"
```

## Development

### Project Structure
```
/metriclayer-mvp
  /ingestion-service    # FastAPI event ingestion
  /processor           # Kafka consumer + processing
  /query-service       # Metrics API (Node.js + GraphQL)
  /infrastructure      # Terraform + K8s manifests
  /clickhouse          # Schemas + materialized views
  /docs               # Documentation
  /tests              # Integration + contract tests
  /scripts            # Utilities and test data generation
```

### Testing
```bash
# Unit tests
make test-unit

# Integration tests  
make test-integration

# Contract tests
make test-contracts

# All tests
make test
```

### Deployment

#### Local K8s (minikube/kind)
```bash
make deploy-local
```

#### AWS EKS
```bash
cd infrastructure/terraform
terraform init
terraform plan -var-file=dev.tfvars
terraform apply
```

## Metrics Implemented

- **DAU**: Daily Active Users (distinct identity_id per UTC day)
- **MRR**: Monthly Recurring Revenue (sum of subscription amounts)

## Security & Compliance

- PII masking for sensitive fields
- RBAC with tenant-scoped API keys
- Audit logging for all operations
- GDPR/CCPA/SOC2 compliance checklist

## Performance Targets

- Query P95 latency: < 1s for simple metrics
- Ingestion throughput: > 10k events/sec
- P99 query latency: < 1s per PRD requirements

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines.

## License

Proprietary - All rights reserved.
