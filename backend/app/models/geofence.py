from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Geofence(Base):
    """Circular geofence defined by center coordinates and radius in meters."""

    __tablename__ = "geofences"
    __table_args__ = (CheckConstraint("radius_m > 0", name="ck_geofences_radius_positive"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    center_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    center_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    radius_m: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class DeviceGeofenceState(Base):
    """Persisted inside/outside state for a device and geofence pair."""

    __tablename__ = "device_geofence_states"

    device_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("devices.device_id", ondelete="CASCADE"),
        primary_key=True,
    )
    geofence_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("geofences.id", ondelete="CASCADE"),
        primary_key=True,
    )
    is_inside: Mapped[bool] = mapped_column(Boolean, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
