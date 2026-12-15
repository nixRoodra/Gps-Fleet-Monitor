export interface DeviceCreate {
  device_id: string;
  name?: string | null;
}

export interface DeviceResponse {
  device_id: string;
  name: string | null;
  last_event_at: string | null;
  last_latitude: number | null;
  last_longitude: number | null;
  last_speed: number | null;
  last_ignition: boolean | null;
  stationary_since: string | null;
  created_at: string;
  updated_at: string;
}

export interface FleetStats {
  total: number;
  active: number;
  inactive: number;
  overspeeding: number;
}

export interface DeviceListResponse {
  devices: DeviceResponse[];
  stats: FleetStats;
}

export interface TelemetryEventItem {
  id: number;
  device_id: string;
  event_id: string;
  event_timestamp: string;
  latitude: number;
  longitude: number;
  speed: number;
  ignition: boolean;
  received_at: string;
}

export interface TelemetryHistoryResponse {
  device_id: string;
  total: number;
  items: TelemetryEventItem[];
}

export type AlertType =
  | "overspeed"
  | "stationary"
  | "inactivity"
  | "geofence_enter"
  | "geofence_exit"
  | (string & {});

export interface AlertResponse {
  id: number;
  device_id: string;
  alert_type: AlertType;
  is_active: boolean;
  triggered_at: string;
  resolved_at: string | null;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface AlertListResponse {
  alerts: AlertResponse[];
  total: number;
}

export interface GeofenceCreate {
  name: string;
  center_latitude: number;
  center_longitude: number;
  radius_m: number;
}

export interface GeofenceResponse {
  id: number;
  name: string;
  center_latitude: number;
  center_longitude: number;
  radius_m: number;
  created_at: string;
}

export interface GeofenceListResponse {
  geofences: GeofenceResponse[];
  total: number;
}

export interface HealthResponse {
  status: string;
  database: string;
}
