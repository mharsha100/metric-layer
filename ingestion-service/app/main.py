"""
Cognifyve Metric Layer - Ingestion Service

FastAPI service for ingesting analytics events with validation,
tenant context, PII masking, and Kafka streaming.
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from fastapi import FastAPI, HTTPException, Depends, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, validator
import uvicorn

from app.auth import get_api_key, verify_tenant_access
from app.kafka_producer import KafkaProducer
from app.models import Event, EventResponse, HealthResponse
from app.settings import Settings
from app.utils import generate_fingerprint, mask_pii_fields

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize settings
settings = Settings()

# Initialize FastAPI app
app = FastAPI(
    title="Cognifyve Metric Layer - Ingestion Service",
    description="Event ingestion API for analytics pipeline",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize Kafka producer
kafka_producer = KafkaProducer(settings.kafka_brokers, settings.kafka_topic)


@app.on_event("startup")
async def startup_event():
    """Initialize services on startup."""
    logger.info("Starting Cognifyve Ingestion Service...")
    await kafka_producer.start()
    logger.info("Ingestion service started successfully")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown."""
    logger.info("Shutting down Ingestion Service...")
    await kafka_producer.stop()
    logger.info("Ingestion service stopped")


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now(timezone.utc).isoformat(),
        service="ingestion-service",
        version="0.1.0"
    )


@app.post("/events", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
async def ingest_event(
    event: Event,
    request: Request,
    api_key: str = Depends(get_api_key)
):
    """
    Ingest a single analytics event.
    
    Validates the event, extracts tenant context, applies PII masking,
    and streams to Kafka for processing.
    """
    try:
        # Extract trace ID from headers or generate new one
        trace_id = request.headers.get("x-trace-id", str(uuid.uuid4()))
        
        # Verify tenant access
        await verify_tenant_access(api_key, event.tenant_id)
        
        # Generate event fingerprint for deduplication
        fingerprint = generate_fingerprint(event)
        
        # Apply PII masking to sensitive fields
        masked_event = mask_pii_fields(event)
        
        # Add processing metadata
        processed_event = {
            **masked_event.dict(),
            "fingerprint": fingerprint,
            "trace_id": trace_id,
            "processed_at": datetime.now(timezone.utc).isoformat()
        }
        
        # Send to Kafka for processing
        await kafka_producer.send_event(processed_event)
        
        logger.info(
            f"Event ingested successfully",
            extra={
                "event_id": event.event_id,
                "tenant_id": event.tenant_id,
                "event_type": event.event_type,
                "trace_id": trace_id
            }
        )
        
        return EventResponse(
            event_id=event.event_id,
            status="accepted",
            timestamp=datetime.now(timezone.utc).isoformat(),
            trace_id=trace_id
        )
        
    except ValueError as e:
        logger.warning(f"Validation error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid event data: {str(e)}"
        )
    except PermissionError as e:
        logger.warning(f"Access denied: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied"
        )
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@app.post("/events/batch", status_code=status.HTTP_201_CREATED)
async def ingest_events_batch(
    events: list[Event],
    request: Request,
    api_key: str = Depends(get_api_key)
):
    """
    Ingest multiple events in a single request.
    
    Validates all events, processes them in parallel, and streams to Kafka.
    """
    if len(events) > settings.max_batch_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Batch size exceeds maximum of {settings.max_batch_size}"
        )
    
    trace_id = request.headers.get("x-trace-id", str(uuid.uuid4()))
    results = []
    
    # Process events in parallel
    tasks = []
    for event in events:
        task = process_single_event(event, api_key, trace_id)
        tasks.append(task)
    
    # Wait for all events to be processed
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Separate successful and failed results
    successful = []
    failed = []
    
    for i, result in enumerate(results):
        if isinstance(result, Exception):
            failed.append({
                "event_id": events[i].event_id,
                "error": str(result)
            })
        else:
            successful.append(result)
    
    return {
        "processed": len(successful),
        "failed": len(failed),
        "results": {
            "successful": successful,
            "failed": failed
        },
        "trace_id": trace_id
    }


async def process_single_event(event: Event, api_key: str, trace_id: str) -> Dict[str, Any]:
    """Process a single event (helper for batch processing)."""
    try:
        await verify_tenant_access(api_key, event.tenant_id)
        fingerprint = generate_fingerprint(event)
        masked_event = mask_pii_fields(event)
        
        processed_event = {
            **masked_event.dict(),
            "fingerprint": fingerprint,
            "trace_id": trace_id,
            "processed_at": datetime.now(timezone.utc).isoformat()
        }
        
        await kafka_producer.send_event(processed_event)
        
        return {
            "event_id": event.event_id,
            "status": "accepted"
        }
        
    except Exception as e:
        raise Exception(f"Failed to process event {event.event_id}: {str(e)}")


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
