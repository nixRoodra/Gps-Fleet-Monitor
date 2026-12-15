from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models import Device, TelemetryEvent
from app.services.ingestion import ingest_telemetry_batch


def _register_device(client: TestClient, device_id: str, name: str | None = None) -> None:
    res = client.post("/api/v1/devices", json={"device_id": device_id, "name": name})
    assert res.status_code == 201


def _record(
    device_id: str,
    event_id: str,
    ts: datetime,
    *,
    lat: float = 37.7749,
    lon: float = -122.4194,
    speed: float = 45.0,
    ignition: bool = True,
) -> dict:
    return {
        "device_id": device_id,
        "event_id": event_id,
        "latitude": lat,
        "longitude": lon,
        "speed": speed,
        "ignition": ignition,
        "event_timestamp": ts.isoformat(),
    }


def test_ingest_single_record_updates_device_and_history(client: TestClient) -> None:
    _register_device(client, "TRK-101", "Truck 101")
    ts = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)

    res = client.post("/api/v1/telemetry", json={"records": [_record("TRK-101", "evt-1", ts, speed=62.5)]})
    assert res.status_code == 200
    body = res.json()
    assert body["summary"] == {"total": 1, "accepted": 1, "duplicate": 0, "conflict": 0, "invalid": 0}
    assert body["results"][0]["status"] == "accepted"

    devices_res = client.get("/api/v1/devices")
    device = devices_res.json()["devices"][0]
    assert device["last_speed"] == 62.5
    assert device["last_latitude"] == 37.7749


def test_ingest_100_records_batch(client: TestClient) -> None:
    _register_device(client, "TRK-100", "Batch Truck")
    base = datetime(2026, 12, 15, 8, 0, 0, tzinfo=timezone.utc)
    records = [
        _record("TRK-100", f"evt-{i}", base + timedelta(seconds=i * 5), speed=40.0 + (i % 10))
        for i in range(100)
    ]
    res = client.post("/api/v1/telemetry", json={"records": records})
    assert res.status_code == 200
    assert res.json()["summary"] == {"total": 100, "accepted": 100, "duplicate": 0, "conflict": 0, "invalid": 0}

    hist = client.get("/api/v1/devices/TRK-100/telemetry?limit=500")
    assert hist.status_code == 200
    assert hist.json()["total"] == 100


def test_batch_size_bounds_return_422(client: TestClient) -> None:
    empty_res = client.post("/api/v1/telemetry", json={"records": []})
    assert empty_res.status_code == 422

    base = datetime(2026, 12, 15, 8, 0, 0, tzinfo=timezone.utc)
    too_many = [_record("TRK-1", f"e-{i}", base) for i in range(501)]
    over_res = client.post("/api/v1/telemetry", json={"records": too_many})
    assert over_res.status_code == 422


def test_mixed_valid_invalid_and_unknown_device_returns_207(client: TestClient) -> None:
    _register_device(client, "TRK-VALID")
    ts = datetime(2026, 12, 15, 9, 0, 0, tzinfo=timezone.utc)

    records = [
        _record("TRK-VALID", "ok-1", ts, speed=50.0),
        _record("TRK-VALID", "bad-lat", ts, lat=120.0),
        _record("TRK-VALID", "bad-speed", ts, speed=-5.0),
        _record("TRK-UNKNOWN", "unknown-1", ts),
        _record("TRK-VALID", "ok-2", ts + timedelta(seconds=10), speed=55.0),
    ]
    res = client.post("/api/v1/telemetry", json={"records": records})
    assert res.status_code == 207
    body = res.json()
    assert body["summary"] == {"total": 5, "accepted": 2, "duplicate": 0, "conflict": 0, "invalid": 3}
    assert [r["status"] for r in body["results"]] == ["accepted", "invalid", "invalid", "invalid", "accepted"]


def test_intra_batch_and_cross_request_duplicates_and_conflicts(client: TestClient) -> None:
    _register_device(client, "TRK-DEDUP")
    ts = datetime(2026, 12, 15, 11, 0, 0, tzinfo=timezone.utc)

    first = client.post(
        "/api/v1/telemetry",
        json={
            "records": [
                _record("TRK-DEDUP", "dup-1", ts, speed=40.0),
                _record("TRK-DEDUP", "dup-1", ts, speed=40.0),
                _record("TRK-DEDUP", "dup-1", ts, speed=99.0),
            ]
        },
    )
    assert first.status_code == 207
    assert first.json()["summary"] == {"total": 3, "accepted": 1, "duplicate": 1, "conflict": 1, "invalid": 0}

    second = client.post(
        "/api/v1/telemetry",
        json={
            "records": [
                _record("TRK-DEDUP", "dup-1", ts, speed=40.0),
                _record("TRK-DEDUP", "dup-1", ts, speed=77.0),
            ]
        },
    )
    assert second.status_code == 207
    assert second.json()["summary"] == {"total": 2, "accepted": 0, "duplicate": 1, "conflict": 1, "invalid": 0}


def test_out_of_order_and_equal_timestamp_preservation(client: TestClient) -> None:
    _register_device(client, "TRK-ORDER")
    t2 = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)
    t1 = t2 - timedelta(minutes=5)

    res1 = client.post("/api/v1/telemetry", json={"records": [_record("TRK-ORDER", "e-2", t2, speed=70.0)]})
    assert res1.status_code == 200

    res2 = client.post(
        "/api/v1/telemetry",
        json={
            "records": [
                _record("TRK-ORDER", "e-1", t1, speed=25.0),
                _record("TRK-ORDER", "e-2b", t2, speed=15.0),
            ]
        },
    )
    assert res2.status_code == 200
    assert res2.json()["summary"]["accepted"] == 2

    device = client.get("/api/v1/devices").json()["devices"][0]
    assert device["last_speed"] == 70.0

    hist = client.get("/api/v1/devices/TRK-ORDER/telemetry")
    assert hist.json()["total"] == 3


def test_history_endpoint_pagination_and_time_filtering(client: TestClient) -> None:
    _register_device(client, "TRK-HIST")
    base = datetime(2026, 12, 15, 13, 0, 0, tzinfo=timezone.utc)
    records = [_record("TRK-HIST", f"h-{i}", base + timedelta(minutes=i)) for i in range(5)]
    assert client.post("/api/v1/telemetry", json={"records": records}).status_code == 200

    page = client.get("/api/v1/devices/TRK-HIST/telemetry?limit=2&offset=1")
    assert page.status_code == 200
    assert page.json()["total"] == 5
    assert len(page.json()["items"]) == 2
    assert page.json()["items"][0]["event_id"] == "h-3"

    filtered = client.get(
        "/api/v1/devices/TRK-HIST/telemetry",
        params={
            "start_time": (base + timedelta(minutes=1)).isoformat(),
            "end_time": (base + timedelta(minutes=3)).isoformat(),
        },
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 3
    assert client.get("/api/v1/devices/NOPE/telemetry").status_code == 404


def test_concurrent_overlapping_batches_thread_safe(tmp_path: Path) -> None:
    db_file = tmp_path / "concurrent.db"
    engine = create_engine(
        f"sqlite+pysqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _record) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

    Base.metadata.create_all(bind=engine)
    SessionMaker = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with SessionMaker() as seed_db:
        seed_db.add_all([Device(device_id="DEV-A"), Device(device_id="DEV-B")])
        seed_db.commit()

    base = datetime(2026, 12, 15, 14, 0, 0, tzinfo=timezone.utc)

    def _worker(worker_id: int) -> dict[str, int]:
        order = ["DEV-A", "DEV-B"] if worker_id % 2 == 0 else ["DEV-B", "DEV-A"]
        records = [
            _record(dev, f"w{worker_id}-{dev}-{i}", base + timedelta(seconds=worker_id * 10 + i), speed=30.0 + worker_id)
            for dev in order
            for i in range(5)
        ]
        with SessionMaker() as db:
            res = ingest_telemetry_batch(db, records)
            return res.summary.model_dump()

    with ThreadPoolExecutor(max_workers=4) as pool:
        summaries = list(pool.map(_worker, range(4)))

    assert all(s["accepted"] == 10 for s in summaries)

    with SessionMaker() as check_db:
        total_events = len(list(check_db.scalars(select(TelemetryEvent)).all()))
        assert total_events == 40
        dev_a = check_db.get(Device, "DEV-A")
        dev_b = check_db.get(Device, "DEV-B")
        assert dev_a is not None and dev_a.last_speed == 33.0
        assert dev_b is not None and dev_b.last_speed == 33.0

    engine.dispose()
