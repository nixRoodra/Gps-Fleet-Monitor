import type {
  AlertListResponse,
  DeviceCreate,
  DeviceListResponse,
  DeviceResponse,
  GeofenceCreate,
  GeofenceListResponse,
  GeofenceResponse,
  HealthResponse,
  TelemetryHistoryResponse,
} from "../types/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
    ...init,
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body?.detail) {
        message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // keep generic status message
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/health");
}

export function fetchDevices(): Promise<DeviceListResponse> {
  return request<DeviceListResponse>("/api/v1/devices");
}

export function createDevice(payload: DeviceCreate): Promise<DeviceResponse> {
  return request<DeviceResponse>("/api/v1/devices", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchDeviceTelemetry(
  deviceId: string,
  params: { limit?: number; offset?: number } = {}
): Promise<TelemetryHistoryResponse> {
  const search = new URLSearchParams();
  if (params.limit !== undefined) search.set("limit", String(params.limit));
  if (params.offset !== undefined) search.set("offset", String(params.offset));
  const query = search.toString();
  return request<TelemetryHistoryResponse>(
    `/api/v1/devices/${encodeURIComponent(deviceId)}/telemetry${query ? `?${query}` : ""}`
  );
}

export function fetchAlerts(params: {
  device_id?: string;
  alert_type?: string;
  is_active?: boolean | null;
  limit?: number;
  offset?: number;
} = {}): Promise<AlertListResponse> {
  const search = new URLSearchParams();
  if (params.device_id) search.set("device_id", params.device_id);
  if (params.alert_type) search.set("alert_type", params.alert_type);
  if (params.is_active !== undefined && params.is_active !== null) {
    search.set("is_active", String(params.is_active));
  }
  if (params.limit !== undefined) search.set("limit", String(params.limit));
  if (params.offset !== undefined) search.set("offset", String(params.offset));
  const query = search.toString();
  return request<AlertListResponse>(`/api/v1/alerts${query ? `?${query}` : ""}`);
}

export function fetchGeofences(): Promise<GeofenceListResponse> {
  return request<GeofenceListResponse>("/api/v1/geofences");
}

export function createGeofence(payload: GeofenceCreate): Promise<GeofenceResponse> {
  return request<GeofenceResponse>("/api/v1/geofences", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
