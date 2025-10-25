"""
Unit tests for the ingestion service.
"""

import pytest
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
from fastapi import HTTPException

from app.main import app
from app.models import Event, EventResponse
from app.auth import verify_tenant_access, get_api_key
from app.utils import generate_fingerprint, mask_pii_fields, mask_email, mask_phone


class TestEventModel:
    """Test Event model validation."""
    
    def test_valid_event(self):
        """Test valid event creation."""
        event_data = {
            "event_id": "550e8400-e29b-41d4-a716-446655440000",
            "tenant_id": "tenant-A",
            "timestamp": datetime.now(timezone.utc),
            "event_type": "user_signup",
            "identity": {"user_id": "u-123", "email": "test@example.com"},
            "properties": {"plan": "premium", "amount": 100}
        }
        
        event = Event(**event_data)
        assert event.event_id == event_data["event_id"]
        assert event.tenant_id == event_data["tenant_id"]
        assert event.event_type == event_data["event_type"]
    
    def test_invalid_event_id(self):
        """Test invalid event ID format."""
        event_data = {
            "event_id": "invalid-uuid",
            "tenant_id": "tenant-A",
            "timestamp": datetime.now(timezone.utc),
            "event_type": "user_signup",
            "identity": {"user_id": "u-123"}
        }
        
        with pytest.raises(ValueError, match="event_id must be a valid UUID v4"):
            Event(**event_data)
    
    def test_invalid_tenant_id(self):
        """Test invalid tenant ID format."""
        event_data = {
            "event_id": "550e8400-e29b-41d4-a716-446655440000",
            "tenant_id": "tenant@A",  # Invalid character
            "timestamp": datetime.now(timezone.utc),
            "event_type": "user_signup",
            "identity": {"user_id": "u-123"}
        }
        
        with pytest.raises(ValueError, match="tenant_id must contain only alphanumeric characters"):
            Event(**event_data)
    
    def test_missing_user_id(self):
        """Test missing required user_id in identity."""
        event_data = {
            "event_id": "550e8400-e29b-41d4-a716-446655440000",
            "tenant_id": "tenant-A",
            "timestamp": datetime.now(timezone.utc),
            "event_type": "user_signup",
            "identity": {"email": "test@example.com"}  # Missing user_id
        }
        
        with pytest.raises(ValueError, match="identity must contain user_id"):
            Event(**event_data)
    
    def test_invalid_email(self):
        """Test invalid email format."""
        event_data = {
            "event_id": "550e8400-e29b-41d4-a716-446655440000",
            "tenant_id": "tenant-A",
            "timestamp": datetime.now(timezone.utc),
            "event_type": "user_signup",
            "identity": {"user_id": "u-123", "email": "invalid-email"}
        }
        
        with pytest.raises(ValueError, match="email must be a valid email address"):
            Event(**event_data)


class TestAPIEndpoints:
    """Test API endpoints."""
    
    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)
    
    @pytest.fixture
    def valid_event_data(self):
        """Valid event data for testing."""
        return {
            "event_id": "550e8400-e29b-41d4-a716-446655440000",
            "tenant_id": "tenant-A",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": "user_signup",
            "identity": {"user_id": "u-123", "email": "test@example.com"},
            "properties": {"plan": "premium", "amount": 100}
        }
    
    def test_health_endpoint(self, client):
        """Test health check endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "ingestion-service"
        assert data["version"] == "0.1.0"
    
    @patch('app.main.kafka_producer')
    @patch('app.main.verify_tenant_access')
    def test_ingest_event_success(self, mock_verify, mock_producer, client, valid_event_data):
        """Test successful event ingestion."""
        # Mock dependencies
        mock_verify.return_value = True
        mock_producer.send_event = AsyncMock(return_value=True)
        
        # Make request
        response = client.post(
            "/events",
            json=valid_event_data,
            headers={"Authorization": "Bearer ck_test_key_tenant_a_12345678901234567890"}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["event_id"] == valid_event_data["event_id"]
        assert data["status"] == "accepted"
        assert "trace_id" in data
    
    def test_ingest_event_missing_auth(self, client, valid_event_data):
        """Test event ingestion without authentication."""
        response = client.post("/events", json=valid_event_data)
        assert response.status_code == 401
    
    def test_ingest_event_invalid_auth(self, client, valid_event_data):
        """Test event ingestion with invalid authentication."""
        response = client.post(
            "/events",
            json=valid_event_data,
            headers={"Authorization": "Bearer invalid-key"}
        )
        assert response.status_code == 401
    
    def test_ingest_event_invalid_data(self, client):
        """Test event ingestion with invalid data."""
        invalid_data = {
            "event_id": "invalid-uuid",
            "tenant_id": "tenant-A",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": "user_signup",
            "identity": {"user_id": "u-123"}
        }
        
        response = client.post(
            "/events",
            json=invalid_data,
            headers={"Authorization": "Bearer ck_test_key_tenant_a_12345678901234567890"}
        )
        assert response.status_code == 400
    
    @patch('app.main.kafka_producer')
    @patch('app.main.verify_tenant_access')
    def test_ingest_events_batch(self, mock_verify, mock_producer, client):
        """Test batch event ingestion."""
        # Mock dependencies
        mock_verify.return_value = True
        mock_producer.send_event = AsyncMock(return_value=True)
        
        # Create batch of events
        events = []
        for i in range(3):
            event_data = {
                "event_id": f"550e8400-e29b-41d4-a716-44665544000{i}",
                "tenant_id": "tenant-A",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event_type": "user_signup",
                "identity": {"user_id": f"u-{i}"},
                "properties": {"plan": "premium"}
            }
            events.append(event_data)
        
        response = client.post(
            "/events/batch",
            json=events,
            headers={"Authorization": "Bearer ck_test_key_tenant_a_12345678901234567890"}
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["processed"] == 3
        assert data["failed"] == 0


class TestUtilityFunctions:
    """Test utility functions."""
    
    def test_generate_fingerprint(self):
        """Test fingerprint generation."""
        event_data = {
            "event_id": "550e8400-e29b-41d4-a716-446655440000",
            "tenant_id": "tenant-A",
            "timestamp": datetime.now(timezone.utc),
            "event_type": "user_signup",
            "identity": {"user_id": "u-123"},
            "properties": {"plan": "premium"}
        }
        
        event = Event(**event_data)
        fingerprint1 = generate_fingerprint(event)
        fingerprint2 = generate_fingerprint(event)
        
        # Fingerprints should be identical for same event
        assert fingerprint1 == fingerprint2
        assert len(fingerprint1) == 64  # SHA256 hex length
    
    def test_mask_email(self):
        """Test email masking."""
        assert mask_email("test@example.com") == "t***t@example.com"
        assert mask_email("a@b.com") == "a@b.com"
        assert mask_email("ab@b.com") == "ab@b.com"
        assert mask_email("abc@b.com") == "a*c@b.com"
    
    def test_mask_phone(self):
        """Test phone number masking."""
        assert mask_phone("1234567890") == "***-***-7890"
        assert mask_phone("+1234567890") == "+1-***-***-7890"
        assert mask_phone("123-456-7890") == "***-***-7890"
    
    def test_mask_pii_fields(self):
        """Test PII field masking."""
        event_data = {
            "event_id": "550e8400-e29b-41d4-a716-446655440000",
            "tenant_id": "tenant-A",
            "timestamp": datetime.now(timezone.utc),
            "event_type": "user_signup",
            "identity": {"user_id": "u-123", "email": "test@example.com"},
            "properties": {"plan": "premium", "phone": "1234567890"}
        }
        
        event = Event(**event_data)
        masked_event = mask_pii_fields(event)
        
        # Email should be masked
        assert masked_event.identity["email"] == "t***t@example.com"
        # Phone should be masked
        assert masked_event.properties["phone"] == "***-***-7890"
        # Other fields should remain unchanged
        assert masked_event.identity["user_id"] == "u-123"
        assert masked_event.properties["plan"] == "premium"


class TestAuthentication:
    """Test authentication functions."""
    
    @pytest.mark.asyncio
    async def test_verify_tenant_access_success(self):
        """Test successful tenant access verification."""
        with patch('app.auth.settings') as mock_settings:
            mock_settings.allowed_api_keys = ["test-key"]
            mock_settings.api_key_tenant_mapping = {"test-key": ["tenant-A"]}
            
            # Mock Redis
            with patch('app.auth.get_redis_client') as mock_redis:
                mock_redis_client = AsyncMock()
                mock_redis_client.get.return_value = None
                mock_redis_client.setex.return_value = True
                mock_redis.return_value = mock_redis_client
                
                result = await verify_tenant_access("test-key", "tenant-A")
                assert result is True
    
    @pytest.mark.asyncio
    async def test_verify_tenant_access_invalid_key(self):
        """Test tenant access verification with invalid key."""
        with patch('app.auth.settings') as mock_settings:
            mock_settings.allowed_api_keys = ["test-key"]
            
            with pytest.raises(HTTPException) as exc_info:
                await verify_tenant_access("invalid-key", "tenant-A")
            
            assert exc_info.value.status_code == 401
    
    @pytest.mark.asyncio
    async def test_verify_tenant_access_wrong_tenant(self):
        """Test tenant access verification with wrong tenant."""
        with patch('app.auth.settings') as mock_settings:
            mock_settings.allowed_api_keys = ["test-key"]
            mock_settings.api_key_tenant_mapping = {"test-key": ["tenant-A"]}
            
            # Mock Redis
            with patch('app.auth.get_redis_client') as mock_redis:
                mock_redis_client = AsyncMock()
                mock_redis_client.get.return_value = None
                mock_redis_client.setex.return_value = True
                mock_redis.return_value = mock_redis_client
                
                with pytest.raises(HTTPException) as exc_info:
                    await verify_tenant_access("test-key", "tenant-B")
                
                assert exc_info.value.status_code == 403
