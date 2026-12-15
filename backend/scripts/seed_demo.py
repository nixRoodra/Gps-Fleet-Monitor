"""Realistic fleet telemetry seeder, offline burst simulator, and end-to-end verifier.

Usage:
  python backend/scripts/seed_demo.py                  # Seed all scenarios + verify use cases
  python backend/scripts/seed_demo.py --live-seconds 30  # Also stream 1s live GPS updates for 30s
"""

import argparse
import math
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import httpx

BASE_URL = os.getenv("GPS_FLEET_API_URL", "http://localhost:8000")


def _ensure_devices(client: httpx.Client, devices: list[dict]) -> None:
    for device in devices:
        resp = client.post("/api/v1/devices", json=device)
        if resp.status_code not in (201, 409):
            resp.raise_for_status()


def _ensure_geofences(client: httpx.Client, geofences: list[dict]) -> list[dict]:
    existing = client.get("/api/v1/geofences").json()["geofences"]
    existing_names = {gf["name"] for gf in existing}
    for gf in geofences:
        if gf["name"] not in existing_names:
            resp = client.post("/api/v1/geofences", json=gf)
            resp.raise_for_status()
    return client.get("/api/v1/geofences").json()["geofences"]


def _generate_offline_burst(device_id: str, start_ts: datetime, count: int = 150) -> list[dict]:
    """Generate `count` buffered GPS points (10s apart) mimicking a disconnected vehicle reconnecting."""
    records: list[dict] = []
    base_lat, base_lon = 37.7550, -122.4450
    for i in range(count):
        ts = start_ts + timedelta(seconds=i * 10)
        progress = i / max(1, count - 1)
        lat = base_lat + 0.025 * progress + 0.0005 * math.sin(i / 6.0)
        lon = base_lon + 0.032 * progress + 0.0005 * math.cos(i / 6.0)
        speed = 48.0 + 14.0 * math.sin(i / 10.0)
        records.append(
            {
                "device_id": device_id,
                "event_id": f"{device_id}-burst-{i:03d}",
                "latitude": round(lat, 6),
                "longitude": round(lon, 6),
                "speed": round(max(0.0, speed), 2),
                "ignition": True,
                "event_timestamp": ts.isoformat(),
            }
        )
    return records


def run_seed_and_verify(base_url: str, live_seconds: int) -> None:
    now = datetime.now(timezone.utc)
    run_tag = uuid.uuid4().hex[:6]

    devices = [
        {"device_id": "TRK-101", "name": "Northbound Hauler"},
        {"device_id": "TRK-102", "name": "Downtown Courier"},
        {"device_id": "VAN-204", "name": "Airport Shuttle (Offline Burst)"},
        {"device_id": "TRK-305", "name": "Harbor Freight (Silent)"},
        {"device_id": "VAN-408", "name": "City Express (Live 1s)"},
        {"device_id": "DEL-509", "name": "East Bay Runner (Edge Cases)"},
    ]

    geofences = [
        {
            "name": "Central Depot",
            "center_latitude": 37.7749,
            "center_longitude": -122.4194,
            "radius_m": 1000.0,
        },
        {
            "name": "Port Terminal",
            "center_latitude": 37.7955,
            "center_longitude": -122.3937,
            "radius_m": 800.0,
        },
        {
            "name": "Airport Hub",
            "center_latitude": 37.7480,
            "center_longitude": -122.4050,
            "radius_m": 900.0,
        },
    ]

    with httpx.Client(base_url=base_url, timeout=20.0) as client:
        health = client.get("/health")
        health.raise_for_status()
        print(f"[1/7] Health check OK: {health.json()}")

        _ensure_devices(client, devices)
        gf_list = _ensure_geofences(client, geofences)
        print(f"[2/7] Devices registered (6) and geofences ready ({len(gf_list)})")

        # Scenario A: TRK-101 route -> Geofence Exit, Overspeed, Resolution, Geofence Enter
        trk101_records = [
            {
                "device_id": "TRK-101",
                "event_id": f"trk101-{run_tag}-1",
                "latitude": 37.7749,
                "longitude": -122.4194,
                "speed": 35.0,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=8)).isoformat(),
            },
            {
                "device_id": "TRK-101",
                "event_id": f"trk101-{run_tag}-2",
                "latitude": 37.7860,
                "longitude": -122.4080,
                "speed": 96.4,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=6)).isoformat(),
            },
            {
                "device_id": "TRK-101",
                "event_id": f"trk101-{run_tag}-3",
                "latitude": 37.7890,
                "longitude": -122.4020,
                "speed": 104.2,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=5)).isoformat(),
            },
            {
                "device_id": "TRK-101",
                "event_id": f"trk101-{run_tag}-4",
                "latitude": 37.7955,
                "longitude": -122.3937,
                "speed": 28.0,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=2)).isoformat(),
            },
        ]
        r_trk101 = client.post("/api/v1/telemetry", json={"records": trk101_records})
        assert r_trk101.status_code == 200, r_trk101.text
        print(f"[3/7] TRK-101 route + overspeed + geofence transitions: {r_trk101.json()['summary']}")

        # Scenario B: TRK-102 stationary drift (<= 2.0 km/h for >= 300s)
        trk102_records = [
            {
                "device_id": "TRK-102",
                "event_id": f"trk102-{run_tag}-1",
                "latitude": 37.7720,
                "longitude": -122.4210,
                "speed": 1.4,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=9)).isoformat(),
            },
            {
                "device_id": "TRK-102",
                "event_id": f"trk102-{run_tag}-2",
                "latitude": 37.7721,
                "longitude": -122.4211,
                "speed": 0.6,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=3)).isoformat(),
            },
            {
                "device_id": "TRK-102",
                "event_id": f"trk102-{run_tag}-3",
                "latitude": 37.7720,
                "longitude": -122.4210,
                "speed": 0.0,
                "ignition": False,
                "event_timestamp": (now - timedelta(minutes=1)).isoformat(),
            },
        ]
        r_trk102 = client.post("/api/v1/telemetry", json={"records": trk102_records})
        assert r_trk102.status_code == 200, r_trk102.text
        print(f"[4/7] TRK-102 stationary drift: {r_trk102.json()['summary']}")

        # Scenario C: VAN-204 disconnected & reconnected sending 150 buffered records in 1 batch
        burst_start = now - timedelta(minutes=26)
        burst_records = _generate_offline_burst("VAN-204", burst_start, count=150)
        r_burst = client.post("/api/v1/telemetry", json={"records": burst_records})
        assert r_burst.status_code == 200, r_burst.text
        print(f"[5/7] VAN-204 150-record offline burst: {r_burst.json()['summary']}")

        # Scenario D: TRK-305 silent device (last ping 12m ago) + DEL-509 mixed-batch edge cases
        silent_ping = {
            "device_id": "TRK-305",
            "event_id": f"trk305-{run_tag}-1",
            "latitude": 37.7640,
            "longitude": -122.4110,
            "speed": 40.0,
            "ignition": True,
            "event_timestamp": (now - timedelta(minutes=12)).isoformat(),
        }
        client.post("/api/v1/telemetry", json={"records": [silent_ping]}).raise_for_status()

        mixed_batch = [
            {
                "device_id": "DEL-509",
                "event_id": f"del-{run_tag}-1",
                "latitude": 37.7680,
                "longitude": -122.4010,
                "speed": 52.0,
                "ignition": True,
                "event_timestamp": (now - timedelta(seconds=30)).isoformat(),
            },
            # Intra-batch identical duplicate
            {
                "device_id": "DEL-509",
                "event_id": f"del-{run_tag}-1",
                "latitude": 37.7680,
                "longitude": -122.4010,
                "speed": 52.0,
                "ignition": True,
                "event_timestamp": (now - timedelta(seconds=30)).isoformat(),
            },
            # Intra-batch identity conflict (same event_id, different speed)
            {
                "device_id": "DEL-509",
                "event_id": f"del-{run_tag}-1",
                "latitude": 37.7680,
                "longitude": -122.4010,
                "speed": 77.0,
                "ignition": True,
                "event_timestamp": (now - timedelta(seconds=30)).isoformat(),
            },
            # Out-of-order historical ping (should store in history without overwriting state)
            {
                "device_id": "DEL-509",
                "event_id": f"del-{run_tag}-old",
                "latitude": 37.7500,
                "longitude": -122.4300,
                "speed": 115.0,
                "ignition": True,
                "event_timestamp": (now - timedelta(minutes=20)).isoformat(),
            },
            # Invalid coordinates
            {
                "device_id": "DEL-509",
                "event_id": f"del-{run_tag}-badlat",
                "latitude": 999.0,
                "longitude": -122.4010,
                "speed": 10.0,
                "ignition": True,
                "event_timestamp": now.isoformat(),
            },
            # Unknown device
            {
                "device_id": "UNKNOWN-999",
                "event_id": f"unk-{run_tag}-1",
                "latitude": 37.77,
                "longitude": -122.41,
                "speed": 20.0,
                "ignition": True,
                "event_timestamp": now.isoformat(),
            },
        ]
        r_mixed = client.post("/api/v1/telemetry", json={"records": mixed_batch})
        assert r_mixed.status_code == 207, (r_mixed.status_code, r_mixed.text)
        mixed_summary = r_mixed.json()["summary"]
        assert mixed_summary == {
            "total": 6,
            "accepted": 2,
            "duplicate": 1,
            "conflict": 1,
            "invalid": 2,
        }, mixed_summary
        print(f"[6/7] DEL-509 mixed-batch (207 Multi-Status) verified: {mixed_summary}")

        # Scenario E: VAN-408 real-time 1-second pings
        ticks = max(3, live_seconds)
        print(f"[7/7] Streaming 1s real-time telemetry for VAN-408 ({ticks} ticks)...")
        for step in range(ticks):
            tick_ts = datetime.now(timezone.utc)
            lat = 37.7480 + 0.0004 * step
            lon = -122.4050 + 0.0005 * step
            speed = 44.0 + (step % 5) * 3.2
            ping = {
                "device_id": "VAN-408",
                "event_id": f"van408-live-{run_tag}-{step}",
                "latitude": round(lat, 6),
                "longitude": round(lon, 6),
                "speed": round(speed, 2),
                "ignition": True,
                "event_timestamp": tick_ts.isoformat(),
            }
            resp = client.post("/api/v1/telemetry", json={"records": [ping]})
            assert resp.status_code == 200
            if step < ticks - 1:
                time.sleep(1.0)

        # Final API verification
        devices_resp = client.get("/api/v1/devices").json()
        van204_hist = client.get("/api/v1/devices/VAN-204/telemetry?limit=5").json()
        del509_dev = next(d for d in devices_resp["devices"] if d["device_id"] == "DEL-509")
        assert abs(del509_dev["last_speed"] - 52.0) < 0.01, "Out-of-order ping overwrote newer state!"
        alerts_resp = client.get("/api/v1/alerts?limit=50").json()

        print("\n=== Verification Summary ===")
        print(f"Fleet Stats: {devices_resp['stats']}")
        print(f"VAN-204 Total History Rows: {van204_hist['total']}")
        print(f"DEL-509 Latest Speed (preserved against out-of-order 115 km/h): {del509_dev['last_speed']} km/h")
        print(f"Total Alerts Recorded: {alerts_resp['total']}")
        for alert in alerts_resp["alerts"][:10]:
            print(
                f"  - [{alert['alert_type']}] {alert['device_id']} "
                f"active={alert['is_active']} triggered={alert['triggered_at']}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed & verify realistic GPS Fleet Monitor data.")
    parser.add_argument(
        "--live-seconds",
        type=int,
        default=3,
        help="Number of 1-second live telemetry ticks to stream (default: 3)",
    )
    args = parser.parse_args()
    run_seed_and_verify(BASE_URL, args.live_seconds)


if __name__ == "__main__":
    main()
