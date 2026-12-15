from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AlertResponse(BaseModel):
    """Serialized operational alert record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    alert_type: str
    is_active: bool
    triggered_at: datetime
    resolved_at: datetime | None = None
    details: dict[str, Any] | None = None
    created_at: datetime


class AlertListResponse(BaseModel):
    """Paginated response payload for GET /api/v1/alerts."""

    alerts: list[AlertResponse]
    total: int
