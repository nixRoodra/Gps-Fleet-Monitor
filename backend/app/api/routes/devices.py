from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.device import Device
from app.schemas.device import DeviceCreate, DeviceListResponse, DeviceResponse, FleetStats

router = APIRouter(prefix="/api/v1/devices", tags=["devices"])


def _to_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. from SQLite) to UTC-aware datetimes."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@router.post("", response_model=DeviceResponse, status_code=status.HTTP_201_CREATED)
def create_device(payload: DeviceCreate, db: Session = Depends(get_db)) -> Device:
    """Register a new fleet device."""
    existing = db.get(Device, payload.device_id)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Device '{payload.device_id}' already exists",
        )

    device = Device(device_id=payload.device_id, name=payload.name)
    db.add(device)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Device '{payload.device_id}' already exists",
        ) from exc

    db.refresh(device)
    return device


@router.get("", response_model=DeviceListResponse)
def list_devices(db: Session = Depends(get_db)) -> DeviceListResponse:
    """List all registered devices along with fleet summary statistics."""
    devices = list(
        db.scalars(select(Device).order_by(Device.created_at.asc(), Device.device_id.asc())).all()
    )

    now = datetime.now(timezone.utc)
    inactivity_window = timedelta(seconds=settings.INACTIVITY_THRESHOLD_SECONDS)

    active = 0
    inactive = 0
    overspeeding = 0

    for device in devices:
        if device.last_event_at is not None and (now - _to_utc(device.last_event_at)) < inactivity_window:
            active += 1
        else:
            inactive += 1

        if device.last_speed is not None and device.last_speed > settings.OVERSPEED_THRESHOLD_KMH:
            overspeeding += 1

    stats = FleetStats(
        total=len(devices),
        active=active,
        inactive=inactive,
        overspeeding=overspeeding,
    )
    return DeviceListResponse(
        devices=[DeviceResponse.model_validate(d) for d in devices],
        stats=stats,
    )
