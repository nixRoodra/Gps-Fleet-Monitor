"""Optional demo data seeder for a running GPS Fleet Monitor backend."""

import os
from datetime import datetime, timedelta, timezone

import httpx

BASE_URL = os.getenv("GPS_FLEET_API_URL", "http://localhost:8000")


def main() -> None:
    now = datetime.now(timezone.utc)
    devices = [
        {"device_id": "TRK-101", "name": "Northbound Hauler"},
        {"device_id": "TRK-102", "name": "Downtown Courier"},
        {"device_id": "VAN-204", "name": "Airport Shuttle"},
    ]
    geofences = [
        {
            "name": "Central Depot",
            "center_latitude": 37.7749,
            "center_longitude": -122.4194,
            "radius_m": 1200.0,
        },
        {
            "name": "Port Terminal",
            "center_latitude": 37.7955,
            "center_longitude": -122.3937,
            "radius_m": 800.0,
        },
    ]

    with httpx.Client(base_url=BASE_URL, timeout=10.0) as client:
        for device in devices:
            resp = client.post("/api/v1/devices", json=device)
            if resp.status_code not in (201, 409):
                resp.raise_for_status()

        for gf in geofences:
            resp = client.post("/api/v1/geofences", json=gf)
            resp.raise_for_status()

        records = [
            {
                "device_id": "TRK-101",
                "event_id": "seed-101-1",
                "latitude": 37.7749,
                "longitude": -122.4194,
                "speed": 42.0,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=10)).isoformat(),
            },
            {
                "device_id": "TRK-101",
                "event_id": "seed-101-2",
                "latitude": 37.7955,
                "longitude": -122.3937,
                "speed": 94.5,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=2)).isoformat(),
            },
            {
                "device_id": "TRK-102",
                "event_id": "seed-102-1",
                "latitude": 37.7760,
                "longitude": -122.4180,
                "speed": 1.0,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=8)).isoformat(),
            },
            {
                "device_id": "TRK-102",
                "event_id": "seed-102-2",
                "latitude": 37.7760,
                "longitude": -122.4180,
                "speed": 0.5,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=1)).isoformat(),
            },
            {
                "device_id": "VAN-204",
                "event_id": "seed-204-1",
                "latitude": 37.7600,
                "longitude": -122.4350,
                "speed": 55.0,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=15)).isoformat(),
            },
        ]
        ingest_resp = client.post("/api/v1/telemetry", json={"records": records})
        ingest_resp.raise_for_status()
        print("Seeded GPS Fleet Monitor demo data:", ingest_resp.json()["summary"])


if __name__ == "__main__":
    main()
