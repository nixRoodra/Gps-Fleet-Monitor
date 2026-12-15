import math

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.telemetry import UTCDatetime


class GeofenceCreate(BaseModel):
    """Payload for creating a circular geofence zone."""

    name: str = Field(..., min_length=1, max_length=255)
    center_latitude: float = Field(..., ge=-90.0, le=90.0, allow_inf_nan=False)
    center_longitude: float = Field(..., ge=-180.0, le=180.0, allow_inf_nan=False)
    radius_m: float = Field(..., gt=0.0, allow_inf_nan=False)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("name must not be blank")
        return stripped

    @field_validator("center_latitude", "center_longitude", "radius_m")
    @classmethod
    def validate_finite_float(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Value must be finite")
        return value


class GeofenceResponse(BaseModel):
    """Serialized circular geofence record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    center_latitude: float
    center_longitude: float
    radius_m: float
    created_at: UTCDatetime


class GeofenceListResponse(BaseModel):
    """Response payload for GET /api/v1/geofences."""

    geofences: list[GeofenceResponse]
    total: int
