#!/usr/bin/env python3
"""
Test Event Generator for Cognifyve Metric Layer MVP

Generates sample events for testing the analytics pipeline.
Supports multiple tenants and event types with realistic data patterns.
"""

import json
import uuid
import random
import argparse
from datetime import datetime, timedelta
from typing import List, Dict, Any
import sys

# Event types and their properties
EVENT_TYPES = {
    "user_signup": {
        "properties": {
            "plan": ["free", "premium", "enterprise"],
            "channel": ["web", "mobile", "api"],
            "referrer": ["google", "facebook", "twitter", "direct", "email"],
            "utm_source": ["google", "facebook", "twitter", "linkedin", "github"],
            "utm_campaign": ["summer_sale", "product_launch", "referral", "retargeting"]
        }
    },
    "user_active": {
        "properties": {
            "session_duration": lambda: random.randint(30, 3600),
            "page_views": lambda: random.randint(1, 50),
            "actions": lambda: random.randint(1, 20),
            "device_type": ["desktop", "mobile", "tablet"],
            "browser": ["chrome", "firefox", "safari", "edge"]
        }
    },
    "payment_completed": {
        "properties": {
            "amount": lambda: round(random.uniform(9.99, 999.99), 2),
            "currency": ["USD", "EUR", "GBP"],
            "payment_method": ["credit_card", "paypal", "stripe", "bank_transfer"],
            "subscription_type": ["monthly", "yearly", "one_time"],
            "plan": ["free", "premium", "enterprise"]
        }
    },
    "onboarding_completed": {
        "properties": {
            "steps_completed": lambda: random.randint(3, 10),
            "time_to_complete": lambda: random.randint(300, 3600),
            "completion_rate": lambda: round(random.uniform(0.6, 1.0), 2),
            "feature_used": ["dashboard", "analytics", "reports", "integrations"]
        }
    }
}

# Sample user identities
SAMPLE_USERS = [
    {"user_id": f"u-{i:03d}", "email": f"user{i}@example.com", "device_id": f"d-{i:03d}"}
    for i in range(1, 101)
]

def generate_event_id() -> str:
    """Generate a unique event ID."""
    return str(uuid.uuid4())

def generate_timestamp(start_date: datetime, end_date: datetime) -> str:
    """Generate a random timestamp between start and end dates."""
    time_between = end_date - start_date
    days_between = time_between.days
    random_days = random.randrange(days_between)
    random_seconds = random.randint(0, 86400)  # Random time within the day
    
    random_date = start_date + timedelta(days=random_days, seconds=random_seconds)
    return random_date.isoformat() + "Z"

def generate_identity(tenant_id: str) -> Dict[str, Any]:
    """Generate a random user identity."""
    user = random.choice(SAMPLE_USERS)
    return {
        "user_id": f"{tenant_id}-{user['user_id']}",
        "email": user["email"],
        "device_id": f"{tenant_id}-{user['device_id']}"
    }

def generate_properties(event_type: str) -> Dict[str, Any]:
    """Generate properties for a given event type."""
    if event_type not in EVENT_TYPES:
        return {}
    
    properties = {}
    for key, value in EVENT_TYPES[event_type]["properties"].items():
        if callable(value):
            properties[key] = value()
        elif isinstance(value, list):
            properties[key] = random.choice(value)
        else:
            properties[key] = value
    
    return properties

def generate_event(tenant_id: str, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
    """Generate a single event."""
    event_type = random.choice(list(EVENT_TYPES.keys()))
    
    return {
        "event_id": generate_event_id(),
        "tenant_id": tenant_id,
        "timestamp": generate_timestamp(start_date, end_date),
        "event_type": event_type,
        "identity": generate_identity(tenant_id),
        "properties": generate_properties(event_type)
    }

def generate_events(count: int, tenants: List[str], days_back: int = 30) -> List[Dict[str, Any]]:
    """Generate a list of events."""
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=days_back)
    
    events = []
    for _ in range(count):
        tenant_id = random.choice(tenants)
        event = generate_event(tenant_id, start_date, end_date)
        events.append(event)
    
    # Sort events by timestamp
    events.sort(key=lambda x: x["timestamp"])
    return events

def save_events_jsonl(events: List[Dict[str, Any]], filename: str):
    """Save events to a JSONL file."""
    with open(filename, 'w') as f:
        for event in events:
            f.write(json.dumps(event) + '\n')

def save_events_json(events: List[Dict[str, Any]], filename: str):
    """Save events to a JSON file."""
    with open(filename, 'w') as f:
        json.dump(events, f, indent=2)

def print_event_summary(events: List[Dict[str, Any]]):
    """Print a summary of generated events."""
    print(f"\nGenerated {len(events)} events")
    
    # Count by tenant
    tenant_counts = {}
    for event in events:
        tenant = event["tenant_id"]
        tenant_counts[tenant] = tenant_counts.get(tenant, 0) + 1
    
    print("\nEvents by tenant:")
    for tenant, count in sorted(tenant_counts.items()):
        print(f"  {tenant}: {count} events")
    
    # Count by event type
    event_type_counts = {}
    for event in events:
        event_type = event["event_type"]
        event_type_counts[event_type] = event_type_counts.get(event_type, 0) + 1
    
    print("\nEvents by type:")
    for event_type, count in sorted(event_type_counts.items()):
        print(f"  {event_type}: {count} events")
    
    # Date range
    timestamps = [event["timestamp"] for event in events]
    print(f"\nDate range: {min(timestamps)} to {max(timestamps)}")

def main():
    parser = argparse.ArgumentParser(description="Generate test events for Cognifyve Metric Layer")
    parser.add_argument("--count", type=int, default=500, help="Number of events to generate")
    parser.add_argument("--tenants", type=str, default="tenant-A,tenant-B,tenant-C", 
                       help="Comma-separated list of tenant IDs")
    parser.add_argument("--days-back", type=int, default=30, 
                       help="Number of days back to generate events")
    parser.add_argument("--output", type=str, default="testdata/events.jsonl",
                       help="Output file path")
    parser.add_argument("--format", choices=["jsonl", "json"], default="jsonl",
                       help="Output format")
    
    args = parser.parse_args()
    
    # Parse tenants
    tenants = [tenant.strip() for tenant in args.tenants.split(",")]
    
    print(f"Generating {args.count} events for tenants: {', '.join(tenants)}")
    print(f"Date range: {args.days_back} days back from now")
    
    # Generate events
    events = generate_events(args.count, tenants, args.days_back)
    
    # Save events
    if args.format == "jsonl":
        save_events_jsonl(events, args.output)
    else:
        save_events_json(events, args.output)
    
    print(f"Events saved to: {args.output}")
    print_event_summary(events)
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
