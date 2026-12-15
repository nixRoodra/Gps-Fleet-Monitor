from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


UTCDatetime = Annotated[datetime, AfterValidator(_ensure_utc)]


class DeviceCreate(BaseModel):
    """Payload for registering a fleet device."""

    device_id: str = Field(..., min_length=1, max_length=64)
    name: str | None = Field(default=None, max_length=255)

    @field_validator("device_id")
    @classmethod
    def validate_device_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("device_id must not be blank")
        return stripped


class DeviceResponse(BaseModel):
    """Serialized fleet device state."""

    model_config = ConfigDict(from_attributes=True)

    device_id: str
    name: str | None = None
    last_event_at: UTCDatetime | None = None
    last_latitude: float | None = None
    last_longitude: float | None = None
    last_speed: float | None = None
    last_ignition: bool | None = None
    stationary_since: UTCDatetime | None = None
    created_at: UTCDatetime
    updated_at: UTCDatetime


class FleetStats(BaseModel):
    """Summary counts across all registered fleet devices."""

    total: int
    active: int
    inactive: int
    overspeeding: int


class DeviceListResponse(BaseModel):
    """Response payload for GET /api/v1/devices."""

    devices: list[DeviceResponse]
    stats: FleetStats
