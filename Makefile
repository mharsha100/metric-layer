# Cognifyve Metric Layer MVP - Development Makefile

.PHONY: help build up down logs test test-unit test-integration test-contracts clean dev-setup

# Default target
help:
	@echo "Cognifyve Metric Layer MVP - Available Commands:"
	@echo ""
	@echo "Development:"
	@echo "  dev-setup     - Initial setup (install dependencies, create test data)"
	@echo "  up            - Start all services with docker-compose"
	@echo "  down          - Stop all services"
	@echo "  logs          - Show logs from all services"
	@echo "  build         - Build all service images"
	@echo ""
	@echo "Testing:"
	@echo "  test          - Run all tests"
	@echo "  test-unit     - Run unit tests only"
	@echo "  test-integration - Run integration tests"
	@echo "  test-contracts - Run API contract tests"
	@echo ""
	@echo "Utilities:"
	@echo "  clean         - Clean up containers and volumes"
	@echo "  generate-events - Generate sample test events"
	@echo "  health-check  - Check health of all services"

# Development setup
dev-setup:
	@echo "Setting up development environment..."
	python -m pip install --upgrade pip
	pip install -r ingestion-service/requirements.txt
	pip install -r processor/requirements.txt
	cd query-service && npm install
	python scripts/generate_test_events.py --count 500 --tenants A,B,C
	@echo "Development setup complete!"

# Docker operations
up:
	docker-compose up -d
	@echo "Services starting... Check status with 'make health-check'"

down:
	docker-compose down

logs:
	docker-compose logs -f

build:
	docker-compose build

# Testing
test: test-unit test-integration test-contracts

test-unit:
	@echo "Running unit tests..."
	cd ingestion-service && python -m pytest tests/unit/ -v
	cd processor && python -m pytest tests/unit/ -v
	cd query-service && npm test

test-integration:
	@echo "Running integration tests..."
	python -m pytest tests/integration/ -v

test-contracts:
	@echo "Running contract tests..."
	python -m pytest tests/contract-tests/ -v

# Utilities
clean:
	docker-compose down -v
	docker system prune -f
	@echo "Cleaned up containers and volumes"

generate-events:
	python scripts/generate_test_events.py --count 500 --tenants A,B,C

health-check:
	@echo "Checking service health..."
	@echo "ClickHouse: $$(curl -s http://localhost:8123/ping || echo 'DOWN')"
	@echo "Redpanda: $$(docker exec metriclayer-redpanda rpk cluster health 2>/dev/null | grep -q 'Healthy' && echo 'UP' || echo 'DOWN')"
	@echo "MinIO: $$(curl -s http://localhost:9000/minio/health/live >/dev/null && echo 'UP' || echo 'DOWN')"
	@echo "Ingestion API: $$(curl -s http://localhost:8000/health >/dev/null && echo 'UP' || echo 'DOWN')"
	@echo "Query API: $$(curl -s http://localhost:8001/health >/dev/null && echo 'UP' || echo 'DOWN')"
	@echo "Redis: $$(docker exec metriclayer-redis redis-cli ping 2>/dev/null || echo 'DOWN')"

# Development helpers
dev-ingestion:
	cd ingestion-service && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-processor:
	cd processor && python -m app.main

dev-query:
	cd query-service && npm run dev

# Database operations
init-clickhouse:
	@echo "Initializing ClickHouse schemas..."
	docker exec metriclayer-clickhouse clickhouse-client --query "CREATE DATABASE IF NOT EXISTS metrics"
	docker exec metriclayer-clickhouse clickhouse-client --database metrics < clickhouse/schemas/events.sql
	docker exec metriclayer-clickhouse clickhouse-client --database metrics < clickhouse/schemas/materialized_views.sql

# Sample API calls
test-ingestion:
	@echo "Testing event ingestion..."
	curl -X POST http://localhost:8000/events \
		-H "Content-Type: application/json" \
		-H "X-API-Key: test-key" \
		-d '{"event_id": "test-123", "tenant_id": "tenant-A", "timestamp": "2025-01-02T16:00:00Z", "event_type": "user_signup", "identity": {"user_id": "u-123"}, "properties": {"plan": "premium"}}'

test-query:
	@echo "Testing metrics query..."
	curl "http://localhost:8001/metrics/dau/query?start_time=2025-01-01&end_time=2025-01-02&tenant_id=tenant-A"
