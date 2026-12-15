import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { fetchDeviceTelemetry } from "../api/client";
import type { DeviceResponse, TelemetryEventItem } from "../types/api";
import { formatCoord, formatTimestamp, getDeviceStatus } from "../utils/format";

interface DeviceDetailPanelProps {
  device: DeviceResponse | null;
  refreshTick: number;
  onClose: () => void;
}

export function DeviceDetailPanel({ device, refreshTick, onClose }: DeviceDetailPanelProps) {
  const [items, setItems] = useState<TelemetryEventItem[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const limit = 15;

  useEffect(() => {
    setOffset(0);
  }, [device?.device_id]);

  useEffect(() => {
    if (!device) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchDeviceTelemetry(device.device_id, { limit, offset })
      .then((res) => {
        if (!cancelled) {
          setItems(res.items);
          setTotal(res.total);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load telemetry");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [device, offset, refreshTick]);

  if (!device) {
    return (
      <div className="flex h-full min-h-[260px] items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-6 text-center text-xs text-slate-500">
        Select a device from the list or map to inspect its latest state and telemetry history.
      </div>
    );
  }

  const status = getDeviceStatus(device);

  return (
    <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/70">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-white">
            {device.device_id}
            {device.name ? ` — ${device.name}` : ""}
          </h2>
          <p className="text-[11px] uppercase text-slate-400">Status: {status}</p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
          title="Close detail panel"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3 border-b border-slate-800 bg-slate-950/40 px-4 py-3 text-xs sm:grid-cols-4">
        <div>
          <span className="text-slate-400">Coordinates</span>
          <p className="mt-0.5 font-mono text-slate-200">
            {formatCoord(device.last_latitude)}, {formatCoord(device.last_longitude)}
          </p>
        </div>
        <div>
          <span className="text-slate-400">Latest Speed</span>
          <p className="mt-0.5 font-medium text-white">
            {device.last_speed !== null ? `${device.last_speed.toFixed(1)} km/h` : "—"}
          </p>
        </div>
        <div>
          <span className="text-slate-400">Ignition</span>
          <p className="mt-0.5 font-medium text-white">
            {device.last_ignition === null ? "—" : device.last_ignition ? "ON" : "OFF"}
          </p>
        </div>
        <div>
          <span className="text-slate-400">Stationary Since</span>
          <p className="mt-0.5 text-slate-200">{formatTimestamp(device.stationary_since)}</p>
        </div>
      </div>

      <div className="flex items-center justify-between px-4 py-2 text-xs text-slate-400">
        <span>Telemetry History ({total} events)</span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={offset === 0 || loading}
            onClick={() => setOffset((o) => Math.max(0, o - limit))}
            className="rounded border border-slate-700 px-2 py-0.5 text-slate-300 hover:bg-slate-800 disabled:opacity-40"
          >
            Prev
          </button>
          <button
            type="button"
            disabled={offset + limit >= total || loading}
            onClick={() => setOffset((o) => o + limit)}
            className="rounded border border-slate-700 px-2 py-0.5 text-slate-300 hover:bg-slate-800 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>

      {error && <p className="px-4 pb-2 text-xs text-rose-400">{error}</p>}

      <div className="max-h-[240px] overflow-auto">
        {items.length === 0 ? (
          <div className="px-4 py-6 text-center text-xs text-slate-500">
            {loading ? "Loading history..." : "No telemetry history recorded yet."}
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-slate-900 text-[11px] uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2 font-medium">Event Time</th>
                <th className="px-3 py-2 font-medium">Event ID</th>
                <th className="px-3 py-2 font-medium">Lat / Lon</th>
                <th className="px-3 py-2 font-medium">Speed</th>
                <th className="px-4 py-2 font-medium">Ignition</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {items.map((ev) => (
                <tr key={ev.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2 text-slate-300">{formatTimestamp(ev.event_timestamp)}</td>
                  <td className="px-3 py-2 font-mono text-[11px] text-slate-400">{ev.event_id}</td>
                  <td className="px-3 py-2 font-mono text-[11px] text-slate-300">
                    {ev.latitude.toFixed(4)}, {ev.longitude.toFixed(4)}
                  </td>
                  <td className="px-3 py-2 text-slate-200">{ev.speed.toFixed(1)} km/h</td>
                  <td className="px-4 py-2">{ev.ignition ? "ON" : "OFF"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
