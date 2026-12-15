from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.device import Device
from app.models.telemetry import TelemetryEvent
from app.schemas.telemetry import (
    TelemetryBatchRequest,
    TelemetryBatchResponse,
    TelemetryEventItem,
    TelemetryHistoryResponse,
    normalize_utc,
)
from app.services.ingestion import ingest_telemetry_batch

router = APIRouter(tags=["telemetry"])


@router.post("/api/v1/telemetry", response_model=TelemetryBatchResponse)
def ingest_telemetry(
    payload: TelemetryBatchRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> TelemetryBatchResponse:
    """Ingest 1-500 telemetry records with independent validation and idempotency."""
    result = ingest_telemetry_batch(db=db, records=payload.records)
    if result.summary.invalid > 0 or result.summary.conflict > 0:
        response.status_code = status.HTTP_207_MULTI_STATUS
    else:
        response.status_code = status.HTTP_200_OK
    return result


@router.get(
    "/api/v1/devices/{device_id}/telemetry",
    response_model=TelemetryHistoryResponse,
)
def get_device_telemetry(
    device_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    start_time: datetime | None = Query(default=None),
    end_time: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
) -> TelemetryHistoryResponse:
    """Retrieve paginated and time-filtered telemetry history for a registered device."""
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{device_id}' not found",
        )

    filters = [TelemetryEvent.device_id == device_id]
    if start_time is not None:
        filters.append(TelemetryEvent.event_timestamp >= normalize_utc(start_time))
    if end_time is not None:
        filters.append(TelemetryEvent.event_timestamp <= normalize_utc(end_time))

    total = db.scalar(select(func.count()).select_from(TelemetryEvent).where(*filters)) or 0
    items = list(
        db.scalars(
            select(TelemetryEvent)
            .where(*filters)
            .order_by(TelemetryEvent.event_timestamp.desc(), TelemetryEvent.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )

    return TelemetryHistoryResponse(
        device_id=device_id,
        total=total,
        items=[TelemetryEventItem.model_validate(item) for item in items],
    )
