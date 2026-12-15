import { useCallback, useEffect, useState } from "react";
import {
  createDevice,
  createGeofence,
  fetchAlerts,
  fetchDevices,
  fetchGeofences,
  fetchHealth,
} from "./api/client";
import { AlertsPanel } from "./components/AlertsPanel";
import { DeviceDetailPanel } from "./components/DeviceDetailPanel";
import { DeviceList } from "./components/DeviceList";
import { FleetMap } from "./components/FleetMap";
import { GeofencesPanel } from "./components/GeofencesPanel";
import { StatsBar } from "./components/StatsBar";
import type {
  AlertResponse,
  DeviceResponse,
  FleetStats,
  GeofenceCreate,
  GeofenceResponse,
} from "./types/api";

const EMPTY_STATS: FleetStats = { total: 0, active: 0, inactive: 0, overspeeding: 0 };

export default function App() {
  const [devices, setDevices] = useState<DeviceResponse[]>([]);
  const [stats, setStats] = useState<FleetStats>(EMPTY_STATS);
  const [geofences, setGeofences] = useState<GeofenceResponse[]>([]);
  const [alerts, setAlerts] = useState<AlertResponse[]>([]);
  const [alertsTotal, setAlertsTotal] = useState(0);
  const [activeAlertsCount, setActiveAlertsCount] = useState(0);

  const [apiHealthy, setApiHealthy] = useState<boolean | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const [selectedDeviceId, setSelectedDeviceId] = useState<string | null>(null);
  const [focusedGeofence, setFocusedGeofence] = useState<GeofenceResponse | null>(null);
  const [pickingLocation, setPickingLocation] = useState(false);
  const [pickedCoords, setPickedCoords] = useState<{ lat: number; lon: number } | null>(null);

  const [deviceFilter, setDeviceFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [activeFilter, setActiveFilter] = useState<"all" | "active" | "resolved">("all");

  const loadAll = useCallback(async () => {
    setIsRefreshing(true);
    try {
      const [healthRes, devicesRes, geofencesRes, alertsRes, activeCountRes] = await Promise.all([
        fetchHealth().then(
          () => true,
          () => false
        ),
        fetchDevices(),
        fetchGeofences(),
        fetchAlerts({
          device_id: deviceFilter || undefined,
          alert_type: typeFilter || undefined,
          is_active:
            activeFilter === "all" ? undefined : activeFilter === "active",
          limit: 100,
        }),
        fetchAlerts({ is_active: true, limit: 1 }),
      ]);

      setApiHealthy(healthRes);
      setDevices(devicesRes.devices);
      setStats(devicesRes.stats);
      setGeofences(geofencesRes.geofences);
      setAlerts(alertsRes.alerts);
      setAlertsTotal(alertsRes.total);
      setActiveAlertsCount(activeCountRes.total);
      setErrorBanner(null);
      setRefreshTick((t) => t + 1);
    } catch (err) {
      setApiHealthy(false);
      setErrorBanner(err instanceof Error ? err.message : "Failed to communicate with API");
    } finally {
      setIsRefreshing(false);
    }
  }, [deviceFilter, typeFilter, activeFilter]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!autoRefresh) return;
    const id = window.setInterval(() => {
      void loadAll();
    }, 10_000);
    return () => window.clearInterval(id);
  }, [autoRefresh, loadAll]);

  async function handleRegisterDevice(deviceId: string, name: string) {
    await createDevice({ device_id: deviceId, name: name || null });
    await loadAll();
    setSelectedDeviceId(deviceId);
  }

  async function handleCreateGeofence(payload: GeofenceCreate) {
    const created = await createGeofence(payload);
    setPickingLocation(false);
    await loadAll();
    setFocusedGeofence(created);
  }

  const selectedDevice = devices.find((d) => d.device_id === selectedDeviceId) ?? null;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <main className="mx-auto max-w-7xl space-y-5 px-4 py-6 sm:px-6">
        <StatsBar
          stats={stats}
          activeAlertsCount={activeAlertsCount}
          apiHealthy={apiHealthy}
          autoRefresh={autoRefresh}
          isRefreshing={isRefreshing}
          onToggleAutoRefresh={() => setAutoRefresh((v) => !v)}
          onRefresh={() => void loadAll()}
        />

        {errorBanner && (
          <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
            {errorBanner}
          </div>
        )}

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <FleetMap
              devices={devices}
              geofences={geofences}
              selectedDeviceId={selectedDeviceId}
              focusedGeofence={focusedGeofence}
              pickingLocation={pickingLocation}
              onSelectDevice={(id) => setSelectedDeviceId(id)}
              onMapPickLocation={(lat, lon) => {
                setPickedCoords({ lat, lon });
                setPickingLocation(false);
              }}
            />
          </div>
          <div className="lg:col-span-5">
            <DeviceList
              devices={devices}
              selectedDeviceId={selectedDeviceId}
              onSelectDevice={(id) => setSelectedDeviceId(id)}
              onRegisterDevice={handleRegisterDevice}
            />
          </div>
        </div>

        <DeviceDetailPanel
          device={selectedDevice}
          refreshTick={refreshTick}
          onClose={() => setSelectedDeviceId(null)}
        />

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <AlertsPanel
              alerts={alerts}
              total={alertsTotal}
              devices={devices}
              deviceFilter={deviceFilter}
              typeFilter={typeFilter}
              activeFilter={activeFilter}
              onDeviceFilterChange={setDeviceFilter}
              onTypeFilterChange={setTypeFilter}
              onActiveFilterChange={setActiveFilter}
            />
          </div>
          <div className="lg:col-span-5">
            <GeofencesPanel
              geofences={geofences}
              pickingLocation={pickingLocation}
              pickedCoords={pickedCoords}
              onTogglePickLocation={() => setPickingLocation((v) => !v)}
              onCreateGeofence={handleCreateGeofence}
              onFocusGeofence={(gf) => setFocusedGeofence(gf)}
            />
          </div>
        </div>
      </main>
    </div>
  );
}
