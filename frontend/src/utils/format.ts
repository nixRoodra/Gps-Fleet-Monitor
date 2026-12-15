import type { DeviceResponse } from "../types/api";

export type DeviceStatus = "overspeeding" | "stationary" | "active" | "inactive";

const INACTIVITY_MS = 5 * 60 * 1000;
const OVERSPEED_KMH = 80;
const STATIONARY_KMH = 2;

export function parseUtcDate(value: string): Date {
  const hasZone = /([zZ]|[+-]\d{2}:\d{2})$/.test(value);
  return new Date(hasZone ? value : `${value}Z`);
}

export function getDeviceStatus(device: DeviceResponse): DeviceStatus {
  if (!device.last_event_at) return "inactive";
  const ageMs = Date.now() - parseUtcDate(device.last_event_at).getTime();
  if (Number.isNaN(ageMs) || ageMs >= INACTIVITY_MS) return "inactive";
  if ((device.last_speed ?? 0) > OVERSPEED_KMH) return "overspeeding";
  if ((device.last_speed ?? 0) <= STATIONARY_KMH) return "stationary";
  return "active";
}

export function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "—";
  const date = parseUtcDate(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

export function formatCoord(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return value.toFixed(5);
}

export function statusColorHex(status: DeviceStatus): string {
  switch (status) {
    case "overspeeding":
      return "#ef4444";
    case "stationary":
      return "#f59e0b";
    case "active":
      return "#10b981";
    case "inactive":
      return "#64748b";
  }
}
