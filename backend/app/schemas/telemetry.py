import math
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator


def normalize_utc(dt: datetime) -> datetime:
    """Ensure datetimes are timezone-aware and normalized to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


UTCDatetime = Annotated[datetime, AfterValidator(normalize_utc)]


class TelemetryRecordIn(BaseModel):
    """Single GPS telemetry ping validated independently within a batch."""

    device_id: str = Field(..., min_length=1, max_length=64)
    event_id: str = Field(..., min_length=1, max_length=128)
    latitude: float = Field(..., ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float = Field(..., ge=-180.0, le=180.0, allow_inf_nan=False)
    speed: float = Field(..., ge=0.0, allow_inf_nan=False)
    ignition: bool
    event_timestamp: datetime

    @field_validator("device_id", "event_id")
    @classmethod
    def validate_non_blank_str(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Value must not be blank")
        return stripped

    @field_validator("latitude", "longitude", "speed")
    @classmethod
    def validate_finite_float(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Value must be finite")
        return value

    @field_validator("event_timestamp")
    @classmethod
    def validate_event_timestamp(cls, value: datetime) -> datetime:
        return normalize_utc(value)


class TelemetryBatchRequest(BaseModel):
    """Unified ingestion payload accepting 1-500 raw records for per-item validation."""

    records: list[dict[str, Any]] = Field(..., min_length=1, max_length=500)


RecordStatus = Literal["accepted", "duplicate", "conflict", "invalid"]


class TelemetryRecordResult(BaseModel):
    """Outcome for a single record in an ingestion batch."""

    index: int
    device_id: str | None = None
    event_id: str | None = None
    status: RecordStatus
    detail: str | None = None


class TelemetryBatchSummary(BaseModel):
    """Aggregate counts for an ingestion batch."""

    total: int
    accepted: int
    duplicate: int
    conflict: int
    invalid: int


class TelemetryBatchResponse(BaseModel):
    """Response payload returned by POST /api/v1/telemetry."""

    summary: TelemetryBatchSummary
    results: list[TelemetryRecordResult]


class TelemetryEventItem(BaseModel):
    """Serialized historical telemetry record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    event_id: str
    event_timestamp: UTCDatetime
    latitude: float
    longitude: float
    speed: float
    ignition: bool
    received_at: UTCDatetime


class TelemetryHistoryResponse(BaseModel):
    """Paginated response payload for GET /api/v1/devices/{device_id}/telemetry."""

    device_id: str
    total: int
    items: list[TelemetryEventItem]
