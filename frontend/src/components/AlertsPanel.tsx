import type { AlertResponse, DeviceResponse } from "../types/api";
import { formatTimestamp } from "../utils/format";

interface AlertsPanelProps {
  alerts: AlertResponse[];
  total: number;
  devices: DeviceResponse[];
  deviceFilter: string;
  typeFilter: string;
  activeFilter: "all" | "active" | "resolved";
  onDeviceFilterChange: (val: string) => void;
  onTypeFilterChange: (val: string) => void;
  onActiveFilterChange: (val: "all" | "active" | "resolved") => void;
}

const ALERT_BADGE: Record<string, string> = {
  overspeed: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  stationary: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  inactivity: "border-slate-500/30 bg-slate-500/15 text-slate-300",
  geofence_enter: "border-sky-500/30 bg-sky-500/10 text-sky-300",
  geofence_exit: "border-indigo-500/30 bg-indigo-500/10 text-indigo-300",
};

export function AlertsPanel({
  alerts,
  total,
  devices,
  deviceFilter,
  typeFilter,
  activeFilter,
  onDeviceFilterChange,
  onTypeFilterChange,
  onActiveFilterChange,
}: AlertsPanelProps) {
  return (
    <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/70">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
        <h2 className="text-sm font-medium text-white">Alerts ({total})</h2>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={deviceFilter}
            onChange={(e) => onDeviceFilterChange(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
          >
            <option value="">All Devices</option>
            {devices.map((d) => (
              <option key={d.device_id} value={d.device_id}>
                {d.device_id}
              </option>
            ))}
          </select>

          <select
            value={typeFilter}
            onChange={(e) => onTypeFilterChange(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
          >
            <option value="">All Types</option>
            <option value="overspeed">Overspeed</option>
            <option value="stationary">Stationary</option>
            <option value="inactivity">Inactivity</option>
            <option value="geofence_enter">Geofence Enter</option>
            <option value="geofence_exit">Geofence Exit</option>
          </select>

          <select
            value={activeFilter}
            onChange={(e) =>
              onActiveFilterChange(e.target.value as "all" | "active" | "resolved")
            }
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
          >
            <option value="all">All Statuses</option>
            <option value="active">Active Only</option>
            <option value="resolved">Resolved Only</option>
          </select>
        </div>
      </div>

      <div className="max-h-[320px] overflow-auto">
        {alerts.length === 0 ? (
          <div className="px-4 py-8 text-center text-xs text-slate-500">
            No alerts matching the selected filters.
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-slate-900 text-[11px] uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2.5 font-medium">Type</th>
                <th className="px-3 py-2.5 font-medium">Device</th>
                <th className="px-3 py-2.5 font-medium">State</th>
                <th className="px-3 py-2.5 font-medium">Triggered</th>
                <th className="px-4 py-2.5 font-medium">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {alerts.map((alert) => (
                <tr key={alert.id} className="hover:bg-slate-800/30">
                  <td className="px-4 py-2.5">
                    <span
                      className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                        ALERT_BADGE[alert.alert_type] ??
                        "border-slate-600 bg-slate-800 text-slate-300"
                      }`}
                    >
                      {alert.alert_type}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 font-medium text-white">{alert.device_id}</td>
                  <td className="px-3 py-2.5">
                    {alert.is_active ? (
                      <span className="text-amber-300">Active</span>
                    ) : (
                      <span className="text-slate-400">Resolved</span>
                    )}
                  </td>
                  <td className="px-3 py-2.5 text-slate-300">
                    {formatTimestamp(alert.triggered_at)}
                  </td>
                  <td className="px-4 py-2.5 font-mono text-[11px] text-slate-400">
                    {alert.details ? JSON.stringify(alert.details) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
