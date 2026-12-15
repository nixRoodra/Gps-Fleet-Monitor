import math
from collections import defaultdict
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.alert import Alert
from app.models.device import Device
from app.models.geofence import DeviceGeofenceState, Geofence
from app.models.telemetry import TelemetryEvent
from app.schemas.telemetry import (
    TelemetryBatchResponse,
    TelemetryBatchSummary,
    TelemetryRecordIn,
    TelemetryRecordResult,
    normalize_utc,
)
from app.services.alerts import evaluate_alerts_for_event


def _extract_raw_str(raw: dict[str, Any], key: str) -> str | None:
    value = raw.get(key)
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


def _format_validation_error(exc: ValidationError) -> str:
    parts: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(item) for item in err.get("loc", ()))
        msg = err.get("msg", "Invalid value")
        parts.append(f"{loc}: {msg}" if loc else msg)
    return "; ".join(parts)


def _payloads_match(
    incoming: TelemetryRecordIn,
    existing: TelemetryRecordIn | TelemetryEvent,
) -> bool:
    return (
        math.isclose(incoming.latitude, existing.latitude, rel_tol=1e-9, abs_tol=1e-9)
        and math.isclose(incoming.longitude, existing.longitude, rel_tol=1e-9, abs_tol=1e-9)
        and math.isclose(incoming.speed, existing.speed, rel_tol=1e-9, abs_tol=1e-9)
        and bool(incoming.ignition) is bool(existing.ignition)
        and normalize_utc(incoming.event_timestamp) == normalize_utc(existing.event_timestamp)
    )


def ingest_telemetry_batch(
    db: Session,
    records: list[dict[str, Any]],
) -> TelemetryBatchResponse:
    """Validate, deduplicate, and atomically ingest a batch of telemetry records."""
    results_by_index: dict[int, TelemetryRecordResult] = {}
    valid_entries: list[tuple[int, TelemetryRecordIn]] = []

    # Step 1: Independent per-record schema validation (zero DB queries).
    for idx, raw_record in enumerate(records):
        try:
            validated = TelemetryRecordIn.model_validate(raw_record)
            valid_entries.append((idx, validated))
        except ValidationError as exc:
            results_by_index[idx] = TelemetryRecordResult(
                index=idx,
                device_id=_extract_raw_str(raw_record, "device_id"),
                event_id=_extract_raw_str(raw_record, "event_id"),
                status="invalid",
                detail=_format_validation_error(exc),
            )

    if valid_entries:
        if db.bind is not None and db.bind.dialect.name == "sqlite" and not db.in_transaction():
            db.execute(text("BEGIN IMMEDIATE"))

        # Step 2: Lock all referenced devices in deterministic lexicographical order.
        unique_device_ids = sorted({rec.device_id for _, rec in valid_entries})
        locked_devices = list(
            db.scalars(
                select(Device)
                .where(Device.device_id.in_(unique_device_ids))
                .order_by(Device.device_id.asc())
                .with_for_update()
            ).all()
        )
        devices_by_id: dict[str, Device] = {d.device_id: d for d in locked_devices}

        registered_entries: list[tuple[int, TelemetryRecordIn]] = []
        for idx, rec in valid_entries:
            if rec.device_id not in devices_by_id:
                results_by_index[idx] = TelemetryRecordResult(
                    index=idx,
                    device_id=rec.device_id,
                    event_id=rec.event_id,
                    status="invalid",
                    detail=f"Unknown device_id '{rec.device_id}'",
                )
            else:
                registered_entries.append((idx, rec))

        if registered_entries:
            # Step 3: Bulk-fetch existing (device_id, event_id) rows in a single query.
            registered_device_ids = sorted({rec.device_id for _, rec in registered_entries})
            registered_event_ids = sorted({rec.event_id for _, rec in registered_entries})

            existing_events = list(
                db.scalars(
                    select(TelemetryEvent).where(
                        TelemetryEvent.device_id.in_(registered_device_ids),
                        TelemetryEvent.event_id.in_(registered_event_ids),
                    )
                ).all()
            )
            existing_by_key: dict[tuple[str, str], TelemetryEvent] = {
                (ev.device_id, ev.event_id): ev for ev in existing_events
            }

            # Step 4: Classify accepted vs duplicate vs conflict (DB + intra-batch).
            intra_batch_seen: dict[tuple[str, str], TelemetryRecordIn] = {}
            accepted_by_device: dict[str, list[tuple[int, TelemetryRecordIn]]] = defaultdict(list)

            for idx, rec in registered_entries:
                key = (rec.device_id, rec.event_id)
                if key in existing_by_key:
                    if _payloads_match(rec, existing_by_key[key]):
                        results_by_index[idx] = TelemetryRecordResult(
                            index=idx,
                            device_id=rec.device_id,
                            event_id=rec.event_id,
                            status="duplicate",
                            detail="Duplicate event_id for device",
                        )
                    else:
                        results_by_index[idx] = TelemetryRecordResult(
                            index=idx,
                            device_id=rec.device_id,
                            event_id=rec.event_id,
                            status="conflict",
                            detail="Conflicting payload for existing event_id",
                        )
                elif key in intra_batch_seen:
                    if _payloads_match(rec, intra_batch_seen[key]):
                        results_by_index[idx] = TelemetryRecordResult(
                            index=idx,
                            device_id=rec.device_id,
                            event_id=rec.event_id,
                            status="duplicate",
                            detail="Duplicate event_id within batch",
                        )
                    else:
                        results_by_index[idx] = TelemetryRecordResult(
                            index=idx,
                            device_id=rec.device_id,
                            event_id=rec.event_id,
                            status="conflict",
                            detail="Conflicting payload for event_id within batch",
                        )
                else:
                    intra_batch_seen[key] = rec
                    accepted_by_device[rec.device_id].append((idx, rec))
                    results_by_index[idx] = TelemetryRecordResult(
                        index=idx,
                        device_id=rec.device_id,
                        event_id=rec.event_id,
                        status="accepted",
                    )

            # Step 5: Bulk-fetch active alerts, geofences, and geofence states.
            active_alerts_by_device: dict[str, dict[str, Alert]] = defaultdict(dict)
            all_geofences: list[Geofence] = []
            geofence_states_by_device: dict[str, dict[int, DeviceGeofenceState]] = defaultdict(dict)

            if accepted_by_device:
                accepted_device_ids = sorted(accepted_by_device)
                active_alerts = list(
                    db.scalars(
                        select(Alert).where(
                            Alert.device_id.in_(accepted_device_ids),
                            Alert.is_active.is_(True),
                        )
                    ).all()
                )
                for alert in active_alerts:
                    active_alerts_by_device[alert.device_id][alert.alert_type] = alert

                all_geofences = list(db.scalars(select(Geofence).order_by(Geofence.id.asc())).all())
                if all_geofences:
                    existing_states = list(
                        db.scalars(
                            select(DeviceGeofenceState).where(
                                DeviceGeofenceState.device_id.in_(accepted_device_ids)
                            )
                        ).all()
                    )
                    for state in existing_states:
                        geofence_states_by_device[state.device_id][state.geofence_id] = state

            # Step 6: Persist accepted events, update Device state, and evaluate alerts.
            for device_id in sorted(accepted_by_device):
                device = devices_by_id[device_id]
                device_records = sorted(
                    accepted_by_device[device_id],
                    key=lambda item: (item[1].event_timestamp, item[0]),
                )
                for _, rec in device_records:
                    db.add(
                        TelemetryEvent(
                            device_id=rec.device_id,
                            event_id=rec.event_id,
                            event_timestamp=rec.event_timestamp,
                            latitude=rec.latitude,
                            longitude=rec.longitude,
                            speed=rec.speed,
                            ignition=rec.ignition,
                        )
                    )
                    is_newer = (
                        device.last_event_at is None
                        or rec.event_timestamp > normalize_utc(device.last_event_at)
                    )
                    if is_newer:
                        device.last_event_at = rec.event_timestamp
                        device.last_latitude = rec.latitude
                        device.last_longitude = rec.longitude
                        device.last_speed = rec.speed
                        device.last_ignition = rec.ignition
                        evaluate_alerts_for_event(
                            db=db,
                            device=device,
                            rec=rec,
                            active_alerts_by_type=active_alerts_by_device[device_id],
                            geofences=all_geofences,
                            geofence_states=geofence_states_by_device[device_id],
                        )

        db.commit()

    ordered_results = [results_by_index[i] for i in range(len(records))]
    summary = TelemetryBatchSummary(
        total=len(ordered_results),
        accepted=sum(1 for r in ordered_results if r.status == "accepted"),
        duplicate=sum(1 for r in ordered_results if r.status == "duplicate"),
        conflict=sum(1 for r in ordered_results if r.status == "conflict"),
        invalid=sum(1 for r in ordered_results if r.status == "invalid"),
    )
    return TelemetryBatchResponse(summary=summary, results=ordered_results)
