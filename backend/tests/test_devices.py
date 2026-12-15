from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Device, Geofence, TelemetryEvent


def test_health_check(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_create_device_success(client: TestClient) -> None:
    response = client.post("/api/v1/devices", json={"device_id": "TRK-001", "name": "Truck 001"})
    assert response.status_code == 201
    data = response.json()
    assert data["device_id"] == "TRK-001"
    assert data["name"] == "Truck 001"
    assert data["last_event_at"] is None


def test_create_device_duplicate_rejected(client: TestClient) -> None:
    first = client.post("/api/v1/devices", json={"device_id": "TRK-002", "name": "Truck 002"})
    assert first.status_code == 201

    second = client.post("/api/v1/devices", json={"device_id": "TRK-002", "name": "Duplicate"})
    assert second.status_code == 409


def test_list_devices_and_stats(client: TestClient, db_session: Session) -> None:
    now = datetime.now(timezone.utc)
    db_session.add_all(
        [
            Device(
                device_id="DEV-ACTIVE",
                name="Active Fast",
                last_event_at=now - timedelta(seconds=30),
                last_speed=95.0,
            ),
            Device(
                device_id="DEV-INACTIVE",
                name="Old Ping",
                last_event_at=now - timedelta(minutes=20),
                last_speed=20.0,
            ),
            Device(device_id="DEV-NEVER", name="Never Seen"),
        ]
    )
    db_session.commit()

    response = client.get("/api/v1/devices")
    assert response.status_code == 200
    body = response.json()
    assert len(body["devices"]) == 3
    assert body["stats"] == {
        "total": 3,
        "active": 1,
        "inactive": 2,
        "overspeeding": 1,
    }


def test_model_constraints_enforced(db_session: Session) -> None:
    db_session.add(Device(device_id="DEV-C1", name="Constraint Check"))
    db_session.commit()

    now = datetime.now(timezone.utc)
    db_session.add(
        TelemetryEvent(
            device_id="DEV-C1",
            event_id="evt-1",
            event_timestamp=now,
            latitude=37.77,
            longitude=-122.41,
            speed=50.0,
            ignition=True,
        )
    )
    db_session.commit()

    db_session.add(
        TelemetryEvent(
            device_id="DEV-C1",
            event_id="evt-1",
            event_timestamp=now,
            latitude=37.77,
            longitude=-122.41,
            speed=50.0,
            ignition=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    db_session.add(
        Geofence(
            name="Invalid Zone",
            center_latitude=37.77,
            center_longitude=-122.41,
            radius_m=-10.0,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
