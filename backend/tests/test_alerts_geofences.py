from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.alert import Alert
from app.models.geofence import DeviceGeofenceState
from app.services.alerts import detect_inactive_devices, haversine_meters


def _register_device(client: TestClient, device_id: str) -> None:
    resp = client.post("/api/v1/devices", json={"device_id": device_id, "name": device_id})
    assert resp.status_code == 201


def _ingest(client: TestClient, records: list[dict]) -> dict:
    resp = client.post("/api/v1/telemetry", json={"records": records})
    assert resp.status_code == 200
    return resp.json()


def test_haversine_meters_accuracy() -> None:
    dist_same = haversine_meters(37.7749, -122.4194, 37.7749, -122.4194)
    assert dist_same == 0.0

    # ~1 degree of latitude is roughly 111.19 km
    dist_lat = haversine_meters(0.0, 0.0, 1.0, 0.0)
    assert 111_000 < dist_lat < 111_400


def test_geofence_crud_and_validation(client: TestClient) -> None:
    bad = client.post(
        "/api/v1/geofences",
        json={
            "name": "Invalid",
            "center_latitude": 37.7749,
            "center_longitude": -122.4194,
            "radius_m": 0,
        },
    )
    assert bad.status_code == 422

    created = client.post(
        "/api/v1/geofences",
        json={
            "name": "HQ Depot",
            "center_latitude": 37.7749,
            "center_longitude": -122.4194,
            "radius_m": 500.0,
        },
    )
    assert created.status_code == 201
    gf = created.json()
    assert gf["name"] == "HQ Depot"
    assert gf["radius_m"] == 500.0

    listed = client.get("/api/v1/geofences")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1


def test_overspeed_non_repetition_and_resolution(client: TestClient) -> None:
    _register_device(client, "TRK-SPD")
    t0 = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)

    _ingest(
        client,
        [
            {
                "device_id": "TRK-SPD",
                "event_id": "s1",
                "latitude": 37.77,
                "longitude": -122.41,
                "speed": 95.0,
                "ignition": True,
                "event_timestamp": t0.isoformat(),
            },
            {
                "device_id": "TRK-SPD",
                "event_id": "s2",
                "latitude": 37.78,
                "longitude": -122.42,
                "speed": 102.0,
                "ignition": True,
                "event_timestamp": (t0 + timedelta(seconds=30)).isoformat(),
            },
        ],
    )

    active = client.get("/api/v1/alerts?device_id=TRK-SPD&alert_type=overspeed&is_active=true").json()
    assert active["total"] == 1

    # Drop below threshold -> resolves active overspeed alert
    _ingest(
        client,
        [
            {
                "device_id": "TRK-SPD",
                "event_id": "s3",
                "latitude": 37.79,
                "longitude": -122.43,
                "speed": 65.0,
                "ignition": True,
                "event_timestamp": (t0 + timedelta(seconds=60)).isoformat(),
            }
        ],
    )
    active_after = client.get("/api/v1/alerts?device_id=TRK-SPD&alert_type=overspeed&is_active=true").json()
    assert active_after["total"] == 0


def test_stationary_duration_non_repetition_and_resolution(client: TestClient) -> None:
    _register_device(client, "TRK-STAT")
    t0 = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)

    _ingest(
        client,
        [
            {
                "device_id": "TRK-STAT",
                "event_id": "st1",
                "latitude": 37.77,
                "longitude": -122.41,
                "speed": 2.0,  # inclusive of STATIONARY_SPEED_THRESHOLD_KMH
                "ignition": True,
                "event_timestamp": t0.isoformat(),
            },
            {
                "device_id": "TRK-STAT",
                "event_id": "st2",
                "latitude": 37.77,
                "longitude": -122.41,
                "speed": 0.5,
                "ignition": True,
                "event_timestamp": (t0 + timedelta(seconds=settings.STATIONARY_DURATION_SECONDS)).isoformat(),
            },
            {
                "device_id": "TRK-STAT",
                "event_id": "st3",
                "latitude": 37.77,
                "longitude": -122.41,
                "speed": 0.0,
                "ignition": False,
                "event_timestamp": (t0 + timedelta(seconds=settings.STATIONARY_DURATION_SECONDS + 120)).isoformat(),
            },
        ],
    )

    alerts = client.get("/api/v1/alerts?device_id=TRK-STAT&alert_type=stationary&is_active=true").json()
    assert alerts["total"] == 1

    # Resume moving -> resolves stationary alert
    _ingest(
        client,
        [
            {
                "device_id": "TRK-STAT",
                "event_id": "st4",
                "latitude": 37.78,
                "longitude": -122.42,
                "speed": 25.0,
                "ignition": True,
                "event_timestamp": (t0 + timedelta(seconds=settings.STATIONARY_DURATION_SECONDS + 180)).isoformat(),
            }
        ],
    )
    alerts_after = client.get("/api/v1/alerts?device_id=TRK-STAT&alert_type=stationary&is_active=true").json()
    assert alerts_after["total"] == 0


def test_inactivity_sweep_non_repetition_and_resolution(client: TestClient, db_session: Session) -> None:
    _register_device(client, "TRK-INACT")
    t0 = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)

    _ingest(
        client,
        [
            {
                "device_id": "TRK-INACT",
                "event_id": "i1",
                "latitude": 37.77,
                "longitude": -122.41,
                "speed": 40.0,
                "ignition": True,
                "event_timestamp": t0.isoformat(),
            }
        ],
    )

    sweep_time = t0 + timedelta(seconds=settings.INACTIVITY_THRESHOLD_SECONDS + 10)
    assert detect_inactive_devices(db_session, now=sweep_time) == 1
    assert detect_inactive_devices(db_session, now=sweep_time + timedelta(seconds=60)) == 0

    active = client.get("/api/v1/alerts?device_id=TRK-INACT&alert_type=inactivity&is_active=true").json()
    assert active["total"] == 1

    # Newer telemetry resolves inactivity alert
    _ingest(
        client,
        [
            {
                "device_id": "TRK-INACT",
                "event_id": "i2",
                "latitude": 37.78,
                "longitude": -122.42,
                "speed": 45.0,
                "ignition": True,
                "event_timestamp": (sweep_time + timedelta(seconds=90)).isoformat(),
            }
        ],
    )
    active_after = client.get("/api/v1/alerts?device_id=TRK-INACT&alert_type=inactivity&is_active=true").json()
    assert active_after["total"] == 0


def test_geofence_initialization_and_enter_exit_transitions(client: TestClient, db_session: Session) -> None:
    _register_device(client, "TRK-GF")
    gf = client.post(
        "/api/v1/geofences",
        json={
            "name": "Depot",
            "center_latitude": 37.7749,
            "center_longitude": -122.4194,
            "radius_m": 500.0,
        },
    ).json()

    t0 = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    # First observation inside -> initializes state, NO alert
    _ingest(
        client,
        [
            {
                "device_id": "TRK-GF",
                "event_id": "g1",
                "latitude": 37.7749,
                "longitude": -122.4194,
                "speed": 10.0,
                "ignition": True,
                "event_timestamp": t0.isoformat(),
            }
        ],
    )
    state = db_session.get(DeviceGeofenceState, ("TRK-GF", gf["id"]))
    assert state is not None and state.is_inside is True
    assert client.get("/api/v1/alerts?device_id=TRK-GF").json()["total"] == 0

    # Stay inside -> NO alert; exit -> geofence_exit; re-enter -> geofence_enter
    _ingest(
        client,
        [
            {
                "device_id": "TRK-GF",
                "event_id": "g2",
                "latitude": 37.7750,
                "longitude": -122.4195,
                "speed": 12.0,
                "ignition": True,
                "event_timestamp": (t0 + timedelta(seconds=10)).isoformat(),
            },
            {
                "device_id": "TRK-GF",
                "event_id": "g3",
                "latitude": 37.8000,
                "longitude": -122.4500,
                "speed": 50.0,
                "ignition": True,
                "event_timestamp": (t0 + timedelta(seconds=20)).isoformat(),
            },
            {
                "device_id": "TRK-GF",
                "event_id": "g4",
                "latitude": 37.7749,
                "longitude": -122.4194,
                "speed": 20.0,
                "ignition": True,
                "event_timestamp": (t0 + timedelta(seconds=30)).isoformat(),
            },
        ],
    )

    alerts = client.get("/api/v1/alerts?device_id=TRK-GF").json()["alerts"]
    types = [a["alert_type"] for a in alerts]
    assert types == ["geofence_enter", "geofence_exit"]


def test_out_of_order_events_do_not_trigger_or_resolve_alerts(client: TestClient) -> None:
    _register_device(client, "TRK-OOO")
    t_new = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    t_old = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)

    _ingest(
        client,
        [
            {
                "device_id": "TRK-OOO",
                "event_id": "new-1",
                "latitude": 37.77,
                "longitude": -122.41,
                "speed": 45.0,
                "ignition": True,
                "event_timestamp": t_new.isoformat(),
            }
        ],
    )
    _ingest(
        client,
        [
            {
                "device_id": "TRK-OOO",
                "event_id": "old-overspeed",
                "latitude": 37.77,
                "longitude": -122.41,
                "speed": 130.0,
                "ignition": True,
                "event_timestamp": t_old.isoformat(),
            }
        ],
    )

    assert client.get("/api/v1/alerts?device_id=TRK-OOO").json()["total"] == 0


def test_get_alerts_filtering_and_pagination(client: TestClient, db_session: Session) -> None:
    _register_device(client, "TRK-F1")
    _register_device(client, "TRK-F2")
    t0 = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)

    db_session.add_all(
        [
            Alert(device_id="TRK-F1", alert_type="overspeed", is_active=True, triggered_at=t0),
            Alert(
                device_id="TRK-F1",
                alert_type="stationary",
                is_active=False,
                triggered_at=t0 + timedelta(minutes=1),
                resolved_at=t0 + timedelta(minutes=5),
            ),
            Alert(
                device_id="TRK-F2",
                alert_type="overspeed",
                is_active=True,
                triggered_at=t0 + timedelta(minutes=2),
            ),
        ]
    )
    db_session.commit()

    all_alerts = client.get("/api/v1/alerts").json()
    assert all_alerts["total"] == 3

    filtered = client.get("/api/v1/alerts?device_id=TRK-F1&alert_type=overspeed&is_active=true").json()
    assert filtered["total"] == 1
    assert filtered["alerts"][0]["device_id"] == "TRK-F1"

    paged = client.get("/api/v1/alerts?limit=1&offset=1").json()
    assert paged["total"] == 3
    assert len(paged["alerts"]) == 1
