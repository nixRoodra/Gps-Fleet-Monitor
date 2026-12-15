import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.alert import Alert
from app.models.device import Device
from app.models.geofence import DeviceGeofenceState, Geofence
from app.schemas.telemetry import TelemetryRecordIn, normalize_utc

EARTH_RADIUS_METERS = 6_371_000.0

ALERT_OVERSPEED = "overspeed"
ALERT_STATIONARY = "stationary"
ALERT_INACTIVITY = "inactivity"
ALERT_GEOFENCE_ENTER = "geofence_enter"
ALERT_GEOFENCE_EXIT = "geofence_exit"


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in meters between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_METERS * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _resolve_active_alert(
    active_alerts_by_type: dict[str, Alert],
    alert_type: str,
    resolved_at: datetime,
) -> None:
    alert = active_alerts_by_type.pop(alert_type, None)
    if alert is not None:
        alert.is_active = False
        alert.resolved_at = resolved_at


def _raise_alert(
    db: Session,
    device_id: str,
    alert_type: str,
    triggered_at: datetime,
    details: dict[str, object],
    active_alerts_by_type: dict[str, Alert] | None = None,
) -> Alert:
    alert = Alert(
        device_id=device_id,
        alert_type=alert_type,
        is_active=True,
        triggered_at=triggered_at,
        details=details,
    )
    db.add(alert)
    if active_alerts_by_type is not None:
        active_alerts_by_type[alert_type] = alert
    return alert


def evaluate_alerts_for_event(
    db: Session,
    device: Device,
    rec: TelemetryRecordIn,
    active_alerts_by_type: dict[str, Alert],
    geofences: list[Geofence],
    geofence_states: dict[int, DeviceGeofenceState],
) -> None:
    """Evaluate all event-driven alert rules for a newer telemetry event."""
    event_ts = rec.event_timestamp

    # 1. Resolve any active inactivity alert because fresh telemetry arrived.
    _resolve_active_alert(active_alerts_by_type, ALERT_INACTIVITY, event_ts)

    # 2. Overspeed evaluation (non-repeating while above threshold; resolves when <= threshold).
    if rec.speed > settings.OVERSPEED_THRESHOLD_KMH:
        if ALERT_OVERSPEED not in active_alerts_by_type:
            _raise_alert(
                db=db,
                device_id=device.device_id,
                alert_type=ALERT_OVERSPEED,
                triggered_at=event_ts,
                details={
                    "speed": rec.speed,
                    "threshold_kmh": settings.OVERSPEED_THRESHOLD_KMH,
                },
                active_alerts_by_type=active_alerts_by_type,
            )
    else:
        _resolve_active_alert(active_alerts_by_type, ALERT_OVERSPEED, event_ts)

    # 3. Stationary duration evaluation (<= threshold km/h regardless of ignition).
    if rec.speed <= settings.STATIONARY_SPEED_THRESHOLD_KMH:
        if device.stationary_since is None:
            device.stationary_since = event_ts
        else:
            stationary_since = normalize_utc(device.stationary_since)
            elapsed_seconds = (event_ts - stationary_since).total_seconds()
            if (
                elapsed_seconds >= settings.STATIONARY_DURATION_SECONDS
                and ALERT_STATIONARY not in active_alerts_by_type
            ):
                _raise_alert(
                    db=db,
                    device_id=device.device_id,
                    alert_type=ALERT_STATIONARY,
                    triggered_at=event_ts,
                    details={
                        "stationary_since": stationary_since.isoformat(),
                        "duration_seconds": elapsed_seconds,
                        "speed": rec.speed,
                    },
                    active_alerts_by_type=active_alerts_by_type,
                )
    else:
        device.stationary_since = None
        _resolve_active_alert(active_alerts_by_type, ALERT_STATIONARY, event_ts)

    # 4. Circular geofence entry/exit evaluation.
    for geofence in geofences:
        distance_m = haversine_meters(
            rec.latitude,
            rec.longitude,
            geofence.center_latitude,
            geofence.center_longitude,
        )
        inside = distance_m <= geofence.radius_m
        state = geofence_states.get(geofence.id)

        if state is None:
            # First observation initializes persisted state without generating a false alert.
            new_state = DeviceGeofenceState(
                device_id=device.device_id,
                geofence_id=geofence.id,
                is_inside=inside,
                updated_at=event_ts,
            )
            db.add(new_state)
            geofence_states[geofence.id] = new_state
            continue

        if state.is_inside == inside:
            continue

        state.is_inside = inside
        state.updated_at = event_ts
        alert_type = ALERT_GEOFENCE_ENTER if inside else ALERT_GEOFENCE_EXIT
        db.add(
            Alert(
                device_id=device.device_id,
                alert_type=alert_type,
                is_active=False,
                triggered_at=event_ts,
                resolved_at=event_ts,
                details={
                    "geofence_id": geofence.id,
                    "geofence_name": geofence.name,
                    "distance_m": round(distance_m, 2),
                    "radius_m": geofence.radius_m,
                },
            )
        )


def detect_inactive_devices(db: Session, now: datetime | None = None) -> int:
    """Create inactivity alerts for silent devices that lack an active inactivity alert."""
    current_time = normalize_utc(now) if now is not None else datetime.now(timezone.utc)
    cutoff = current_time - timedelta(seconds=settings.INACTIVITY_THRESHOLD_SECONDS)

    if db.bind is not None and db.bind.dialect.name == "sqlite" and not db.in_transaction():
        db.execute(text("BEGIN IMMEDIATE"))

    active_inactivity_subq = select(Alert.device_id).where(
        Alert.alert_type == ALERT_INACTIVITY,
        Alert.is_active.is_(True),
    )
    stale_devices = list(
        db.scalars(
            select(Device)
            .where(
                Device.last_event_at.is_not(None),
                Device.last_event_at <= cutoff,
                Device.device_id.not_in(active_inactivity_subq),
            )
            .order_by(Device.device_id.asc())
            .with_for_update()
        ).all()
    )

    created = 0
    for device in stale_devices:
        last_event_at = normalize_utc(device.last_event_at)  # type: ignore[arg-type]
        silent_seconds = (current_time - last_event_at).total_seconds()
        _raise_alert(
            db=db,
            device_id=device.device_id,
            alert_type=ALERT_INACTIVITY,
            triggered_at=current_time,
            details={
                "last_event_at": last_event_at.isoformat(),
                "silent_seconds": round(silent_seconds, 2),
                "threshold_seconds": settings.INACTIVITY_THRESHOLD_SECONDS,
            },
        )
        created += 1

    db.commit()
    return created
