"""Realistic GPS fleet simulator and seeder.

Simulates real-world GPS tracker behavior:
- Road-corridor waypoint interpolation with physical speed/distance integration
- Realistic acceleration, braking, highway overspeeding, and intersection stops
- GPS drift (0.2 - 1.6 km/h) when idling/parked
- Disconnected vehicle buffering 150+ points and flushing in a single batch
- Occasional network-retry duplicates and delayed out-of-order packets
- Continuous 1-second live telemetry streaming

Usage:
  python backend/scripts/seed_demo.py --once             # Seed realistic history + burst and exit
  python backend/scripts/seed_demo.py --live-seconds 60  # Seed + stream live 1s GPS for 60s
  python backend/scripts/seed_demo.py --stream-only      # Stream live 1s GPS continuously (Ctrl+C to stop)
"""

import argparse
import math
import os
import random
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import httpx

BASE_URL = os.getenv("GPS_FLEET_API_URL", "http://localhost:8000")
EARTH_RADIUS_M = 6_371_000.0


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _interpolate_point(
    lat1: float, lon1: float, lat2: float, lon2: float, frac: float
) -> tuple[float, float]:
    return (
        lat1 + (lat2 - lat1) * frac,
        lon1 + (lon2 - lon1) * frac,
    )


@dataclass
class SimulatedVehicle:
    """State machine for a physically plausible GPS-equipped vehicle."""

    device_id: str
    name: str
    waypoints: list[tuple[float, float, float]]  # (lat, lon, target_speed_kmh)
    mode: str = "route"  # "route" | "idle" | "silent" | "burst_reconnect"
    seg_idx: int = 0
    seg_progress_m: float = 0.0
    speed_kmh: float = 0.0
    ignition: bool = True
    rng: random.Random = field(default_factory=lambda: random.Random(42))

    def step(self, dt_seconds: float, ts: datetime, run_tag: str, seq: int) -> dict:
        if self.mode == "idle":
            base_lat, base_lon, _ = self.waypoints[0]
            # Realistic GPS multipath drift while parked/idling
            lat = base_lat + self.rng.uniform(-0.000012, 0.000012)
            lon = base_lon + self.rng.uniform(-0.000012, 0.000012)
            speed = round(self.rng.uniform(0.0, 1.5), 2)
            return {
                "device_id": self.device_id,
                "event_id": f"{self.device_id}-{run_tag}-{seq}",
                "latitude": round(lat, 6),
                "longitude": round(lon, 6),
                "speed": speed,
                "ignition": self.ignition,
                "event_timestamp": ts.isoformat(),
            }

        lat1, lon1, _ = self.waypoints[self.seg_idx]
        next_idx = (self.seg_idx + 1) % len(self.waypoints)
        lat2, lon2, target_speed = self.waypoints[next_idx]

        # Smooth acceleration / braking toward segment target speed + minor traffic variance
        desired = max(0.0, target_speed + self.rng.uniform(-3.0, 3.0))
        delta_v = desired - self.speed_kmh
        max_accel = 8.0 * dt_seconds  # ~8 km/h per second
        if abs(delta_v) <= max_accel:
            self.speed_kmh = desired
        else:
            self.speed_kmh += max_accel if delta_v > 0 else -max_accel

        seg_len_m = max(1.0, _haversine_m(lat1, lon1, lat2, lon2))
        distance_m = (self.speed_kmh / 3.6) * dt_seconds
        self.seg_progress_m += distance_m

        while self.seg_progress_m >= seg_len_m:
            self.seg_progress_m -= seg_len_m
            self.seg_idx = next_idx
            lat1, lon1, _ = self.waypoints[self.seg_idx]
            next_idx = (self.seg_idx + 1) % len(self.waypoints)
            lat2, lon2, _ = self.waypoints[next_idx]
            seg_len_m = max(1.0, _haversine_m(lat1, lon1, lat2, lon2))

        frac = self.seg_progress_m / seg_len_m
        lat, lon = _interpolate_point(lat1, lon1, lat2, lon2, frac)
        # Realistic ±1.5m GPS noise
        lat += self.rng.uniform(-0.000014, 0.000014)
        lon += self.rng.uniform(-0.000014, 0.000014)

        return {
            "device_id": self.device_id,
            "event_id": f"{self.device_id}-{run_tag}-{seq}",
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "speed": round(max(0.0, self.speed_kmh), 2),
            "ignition": True,
            "event_timestamp": ts.isoformat(),
        }


def _build_fleet() -> list[SimulatedVehicle]:
    return [
        # Highway & Embarcadero loop: leaves Central Depot, speeds on Embarcadero/I-80, enters Port Terminal
        SimulatedVehicle(
            device_id="TRK-101",
            name="Northbound Hauler",
            rng=random.Random(101),
            waypoints=[
                (37.7749, -122.4194, 25.0),  # Central Depot (Market & 9th)
                (37.7795, -122.4110, 48.0),  # Market St
                (37.7865, -122.4005, 86.0),  # Highway approach (overspeed > 80)
                (37.7920, -122.3945, 94.0),  # Embarcadero fast stretch
                (37.7955, -122.3937, 28.0),  # Port Terminal (enters geofence, slows)
                (37.7995, -122.4015, 45.0),  # North Waterfront
                (37.7890, -122.4125, 52.0),  # Return via Columbus/Polk
            ],
        ),
        # Stationary / idling courier parked near Mission & 16th
        SimulatedVehicle(
            device_id="TRK-102",
            name="Downtown Courier",
            mode="idle",
            ignition=True,
            rng=random.Random(102),
            waypoints=[(37.7650, -122.4196, 0.0)],
        ),
        # Disconnected & reconnecting shuttle: buffers 150 points along US-101 / Airport Hub
        SimulatedVehicle(
            device_id="VAN-204",
            name="Airport Shuttle",
            mode="burst_reconnect",
            rng=random.Random(204),
            waypoints=[
                (37.7420, -122.4080, 55.0),
                (37.7480, -122.4050, 62.0),  # Airport Hub geofence
                (37.7565, -122.4025, 72.0),  # US-101 North
                (37.7660, -122.4005, 68.0),  # Potrero Hill
                (37.7735, -122.4095, 40.0),  # SOMA
                (37.7610, -122.4130, 50.0),  # Return South
            ],
        ),
        # Silent vehicle: stopped transmitting 12 minutes ago
        SimulatedVehicle(
            device_id="TRK-305",
            name="Harbor Freight",
            mode="silent",
            rng=random.Random(305),
            waypoints=[(37.7615, -122.3885, 38.0)],
        ),
        # Live city delivery van streaming every 1s around SOMA & Mission
        SimulatedVehicle(
            device_id="VAN-408",
            name="City Express",
            rng=random.Random(408),
            waypoints=[
                (37.7765, -122.4040, 36.0),
                (37.7820, -122.3980, 44.0),
                (37.7855, -122.4085, 32.0),
                (37.7785, -122.4165, 40.0),
                (37.7715, -122.4120, 46.0),
            ],
        ),
        # East Bay Runner: mixed traffic + occasional delayed/duplicate packets
        SimulatedVehicle(
            device_id="DEL-509",
            name="East Bay Runner",
            rng=random.Random(509),
            waypoints=[
                (37.7840, -122.4290, 42.0),
                (37.7895, -122.4210, 58.0),
                (37.7835, -122.4150, 35.0),
                (37.7775, -122.4240, 48.0),
            ],
        ),
    ]


def _ensure_setup(client: httpx.Client, fleet: list[SimulatedVehicle]) -> None:
    for v in fleet:
        resp = client.post("/api/v1/devices", json={"device_id": v.device_id, "name": v.name})
        if resp.status_code not in (201, 409):
            resp.raise_for_status()

    geofences = [
        {
            "name": "Central Depot",
            "center_latitude": 37.7749,
            "center_longitude": -122.4194,
            "radius_m": 900.0,
        },
        {
            "name": "Port Terminal",
            "center_latitude": 37.7955,
            "center_longitude": -122.3937,
            "radius_m": 750.0,
        },
        {
            "name": "Airport Hub",
            "center_latitude": 37.7480,
            "center_longitude": -122.4050,
            "radius_m": 850.0,
        },
    ]
    existing_names = {gf["name"] for gf in client.get("/api/v1/geofences").json()["geofences"]}
    for gf in geofences:
        if gf["name"] not in existing_names:
            client.post("/api/v1/geofences", json=gf).raise_for_status()


def _seed_historical_data(client: httpx.Client, fleet: list[SimulatedVehicle], run_tag: str) -> None:
    now = datetime.now(timezone.utc)

    # 1. Seed 15 minutes of 15s-interval road telemetry for active/idle vehicles
    batch: list[dict] = []
    hist_start = now - timedelta(minutes=15)
    for step_idx in range(60):
        ts = hist_start + timedelta(seconds=step_idx * 15)
        for v in fleet:
            if v.mode in ("route", "idle"):
                batch.append(v.step(15.0, ts, f"hist-{run_tag}", step_idx))

    for i in range(0, len(batch), 250):
        chunk = batch[i : i + 250]
        r = client.post("/api/v1/telemetry", json={"records": chunk})
        r.raise_for_status()
        print(f"Seeded historical chunk ({len(chunk)} records): {r.json()['summary']}")

    # 2. Disconnected vehicle VAN-204 reconnects and uploads 150 buffered 10s records
    van204 = next(v for v in fleet if v.device_id == "VAN-204")
    burst_start = now - timedelta(minutes=25)
    burst_records = [
        van204.step(10.0, burst_start + timedelta(seconds=i * 10), f"burst-{run_tag}", i)
        for i in range(150)
    ]
    r_burst = client.post("/api/v1/telemetry", json={"records": burst_records})
    r_burst.raise_for_status()
    print(f"VAN-204 offline reconnect burst (150 records): {r_burst.json()['summary']}")

    # 3. Silent vehicle TRK-305 sent its last ping 12 minutes ago
    trk305 = next(v for v in fleet if v.device_id == "TRK-305")
    silent_ping = trk305.step(1.0, now - timedelta(minutes=12), f"silent-{run_tag}", 0)
    client.post("/api/v1/telemetry", json={"records": [silent_ping]}).raise_for_status()

    # 4. Simulate a network-retry duplicate + out-of-order late packet for DEL-509
    late_packet = {
        "device_id": "DEL-509",
        "event_id": f"DEL-509-late-{run_tag}",
        "latitude": 37.7840,
        "longitude": -122.4290,
        "speed": 41.5,
        "ignition": True,
        "event_timestamp": (now - timedelta(minutes=22)).isoformat(),
    }
    dup_packet = burst_records[-1]
    r_edge = client.post("/api/v1/telemetry", json={"records": [late_packet, dup_packet]})
    r_edge.raise_for_status()
    print(f"Edge-case check (late out-of-order + duplicate retry): {r_edge.json()['summary']}")


def _stream_live(
    client: httpx.Client,
    fleet: list[SimulatedVehicle],
    run_tag: str,
    live_seconds: int | None,
) -> None:
    live_vehicles = [v for v in fleet if v.mode in ("route", "idle", "burst_reconnect")]
    tick = 0
    print(
        "Streaming live 1-second GPS telemetry"
        + (f" for {live_seconds}s..." if live_seconds is not None else " continuously (Ctrl+C to stop)...")
    )
    while live_seconds is None or tick < live_seconds:
        ts = datetime.now(timezone.utc)
        records = [v.step(1.0, ts, f"live-{run_tag}", tick) for v in live_vehicles]
        resp = client.post("/api/v1/telemetry", json={"records": records})
        resp.raise_for_status()
        if tick % 10 == 0:
            trk = next(r for r in records if r["device_id"] == "TRK-101")
            print(
                f"  [tick {tick:>4}] sent {len(records)} pings | "
                f"TRK-101 @ ({trk['latitude']}, {trk['longitude']}) {trk['speed']} km/h"
            )
        tick += 1
        time.sleep(1.0)


def main() -> None:
    parser = argparse.ArgumentParser(description="Realistic GPS Fleet Monitor simulator.")
    parser.add_argument("--once", action="store_true", help="Seed historical data & burst, then exit.")
    parser.add_argument(
        "--stream-only",
        action="store_true",
        help="Skip historical seeding and stream live 1s GPS telemetry continuously.",
    )
    parser.add_argument(
        "--live-seconds",
        type=int,
        default=None,
        help="Stream live 1s telemetry for N seconds (default: continuous unless --once).",
    )
    args = parser.parse_args()

    fleet = _build_fleet()
    run_tag = uuid.uuid4().hex[:6]

    with httpx.Client(base_url=BASE_URL, timeout=20.0) as client:
        client.get("/health").raise_for_status()
        _ensure_setup(client, fleet)

        if not args.stream_only:
            _seed_historical_data(client, fleet, run_tag)

        if not args.once:
            try:
                _stream_live(client, fleet, run_tag, args.live_seconds)
            except KeyboardInterrupt:
                print("\nLive GPS stream stopped.")


if __name__ == "__main__":
    main()
