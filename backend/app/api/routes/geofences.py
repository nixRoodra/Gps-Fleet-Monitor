from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.geofence import Geofence
from app.schemas.geofence import GeofenceCreate, GeofenceListResponse, GeofenceResponse

router = APIRouter(prefix="/api/v1/geofences", tags=["geofences"])


@router.post("", response_model=GeofenceResponse, status_code=status.HTTP_201_CREATED)
def create_geofence(payload: GeofenceCreate, db: Session = Depends(get_db)) -> Geofence:
    """Create a new circular geofence."""
    geofence = Geofence(
        name=payload.name,
        center_latitude=payload.center_latitude,
        center_longitude=payload.center_longitude,
        radius_m=payload.radius_m,
    )
    db.add(geofence)
    db.commit()
    db.refresh(geofence)
    return geofence


@router.get("", response_model=GeofenceListResponse)
def list_geofences(db: Session = Depends(get_db)) -> GeofenceListResponse:
    """List all circular geofences."""
    geofences = list(
        db.scalars(select(Geofence).order_by(Geofence.created_at.asc(), Geofence.id.asc())).all()
    )
    return GeofenceListResponse(
        geofences=[GeofenceResponse.model_validate(g) for g in geofences],
        total=len(geofences),
    )
