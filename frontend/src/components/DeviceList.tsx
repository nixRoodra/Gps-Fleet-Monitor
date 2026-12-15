import { Plus, Search } from "lucide-react";
import { useState } from "react";
import type { DeviceResponse } from "../types/api";
import { formatTimestamp, getDeviceStatus } from "../utils/format";

interface DeviceListProps {
  devices: DeviceResponse[];
  selectedDeviceId: string | null;
  onSelectDevice: (deviceId: string) => void;
  onRegisterDevice: (deviceId: string, name: string) => Promise<void>;
}

const STATUS_BADGE: Record<string, string> = {
  active: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  stationary: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  overspeeding: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  inactive: "border-slate-600/40 bg-slate-700/30 text-slate-400",
};

export function DeviceList({
  devices,
  selectedDeviceId,
  onSelectDevice,
  onRegisterDevice,
}: DeviceListProps) {
  const [search, setSearch] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [newId, setNewId] = useState("");
  const [newName, setNewName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filtered = devices.filter((d) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      d.device_id.toLowerCase().includes(q) ||
      (d.name ?? "").toLowerCase().includes(q)
    );
  });

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!newId.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      await onRegisterDevice(newId.trim(), newName.trim());
      setNewId("");
      setNewName("");
      setShowForm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register device");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/70">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
        <h2 className="text-sm font-medium text-white">Devices ({devices.length})</h2>
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search device..."
              className="w-40 rounded-lg border border-slate-700 bg-slate-950 py-1 pr-2.5 pl-8 text-xs text-slate-200 placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
          <button
            type="button"
            onClick={() => setShowForm((v) => !v)}
            className="inline-flex items-center gap-1 rounded-lg bg-sky-600 px-2.5 py-1 text-xs font-medium text-white transition hover:bg-sky-500"
          >
            <Plus className="h-3.5 w-3.5" />
            Register
          </button>
        </div>
      </div>

      {showForm && (
        <form
          onSubmit={handleSubmit}
          className="space-y-2 border-b border-slate-800 bg-slate-950/60 px-4 py-3"
        >
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <input
              type="text"
              required
              placeholder="Device ID (e.g. TRK-101)"
              value={newId}
              onChange={(e) => setNewId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
            />
            <input
              type="text"
              placeholder="Name (optional)"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
          {error && <p className="text-xs text-rose-400">{error}</p>}
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded-lg px-2.5 py-1 text-xs text-slate-400 hover:text-white"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-emerald-600 px-3 py-1 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              {submitting ? "Saving..." : "Save Device"}
            </button>
          </div>
        </form>
      )}

      <div className="max-h-[340px] overflow-auto">
        {filtered.length === 0 ? (
          <div className="px-4 py-10 text-center text-xs text-slate-500">
            No devices found. Register a device to begin ingesting telemetry.
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-slate-900/95 text-[11px] uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2.5 font-medium">Device</th>
                <th className="px-3 py-2.5 font-medium">Status</th>
                <th className="px-3 py-2.5 font-medium">Speed</th>
                <th className="px-3 py-2.5 font-medium">Ignition</th>
                <th className="px-4 py-2.5 font-medium">Last Event</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {filtered.map((device) => {
                const status = getDeviceStatus(device);
                const selected = device.device_id === selectedDeviceId;
                return (
                  <tr
                    key={device.device_id}
                    onClick={() => onSelectDevice(device.device_id)}
                    className={`cursor-pointer transition ${
                      selected ? "bg-sky-500/10" : "hover:bg-slate-800/40"
                    }`}
                  >
                    <td className="px-4 py-2.5">
                      <div className="font-medium text-white">{device.device_id}</div>
                      {device.name && (
                        <div className="text-[11px] text-slate-400">{device.name}</div>
                      )}
                    </td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${STATUS_BADGE[status]}`}
                      >
                        {status}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-slate-200">
                      {device.last_speed !== null ? `${device.last_speed.toFixed(1)} km/h` : "—"}
                    </td>
                    <td className="px-3 py-2.5">
                      {device.last_ignition === null ? (
                        <span className="text-slate-500">—</span>
                      ) : device.last_ignition ? (
                        <span className="text-emerald-400">ON</span>
                      ) : (
                        <span className="text-slate-400">OFF</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-slate-400">
                      {formatTimestamp(device.last_event_at)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
