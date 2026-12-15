from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
    last_event_at: datetime | None = None
    last_latitude: float | None = None
    last_longitude: float | None = None
    last_speed: float | None = None
    last_ignition: bool | None = None
    stationary_since: datetime | None = None
    created_at: datetime
    updated_at: datetime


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
