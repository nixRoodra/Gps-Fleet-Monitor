from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.alert import Alert
from app.schemas.alert import AlertListResponse, AlertResponse

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


@router.get("", response_model=AlertListResponse)
def list_alerts(
    device_id: str | None = Query(default=None),
    alert_type: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> AlertListResponse:
    """List operational alerts with optional filtering and pagination."""
    filters = []
    if device_id is not None:
        filters.append(Alert.device_id == device_id)
    if alert_type is not None:
        filters.append(Alert.alert_type == alert_type)
    if is_active is not None:
        filters.append(Alert.is_active.is_(is_active))

    total = db.scalar(select(func.count()).select_from(Alert).where(*filters)) or 0
    alerts = list(
        db.scalars(
            select(Alert)
            .where(*filters)
            .order_by(Alert.triggered_at.desc(), Alert.id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )
    return AlertListResponse(
        alerts=[AlertResponse.model_validate(a) for a in alerts],
        total=total,
    )
