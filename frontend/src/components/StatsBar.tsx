import { Activity, AlertTriangle, Gauge, Radio, RefreshCw, Truck, WifiOff } from "lucide-react";
import type { FleetStats } from "../types/api";

interface StatsBarProps {
  stats: FleetStats;
  activeAlertsCount: number;
  apiHealthy: boolean | null;
  autoRefresh: boolean;
  isRefreshing: boolean;
  onToggleAutoRefresh: () => void;
  onRefresh: () => void;
}

export function StatsBar({
  stats,
  activeAlertsCount,
  apiHealthy,
  autoRefresh,
  isRefreshing,
  onToggleAutoRefresh,
  onRefresh,
}: StatsBarProps) {
  const cards = [
    {
      label: "Total Devices",
      value: stats.total,
      icon: Truck,
      accent: "text-sky-400 border-sky-500/20 bg-sky-500/5",
    },
    {
      label: "Active",
      value: stats.active,
      icon: Activity,
      accent: "text-emerald-400 border-emerald-500/20 bg-emerald-500/5",
    },
    {
      label: "Inactive",
      value: stats.inactive,
      icon: WifiOff,
      accent: "text-slate-400 border-slate-700 bg-slate-900/60",
    },
    {
      label: "Overspeeding",
      value: stats.overspeeding,
      icon: Gauge,
      accent: "text-rose-400 border-rose-500/20 bg-rose-500/5",
    },
    {
      label: "Active Alerts",
      value: activeAlertsCount,
      icon: AlertTriangle,
      accent: "text-amber-400 border-amber-500/20 bg-amber-500/5",
    },
  ];

  return (
    <header className="border-b border-slate-800 bg-slate-950/90 px-4 py-3 backdrop-blur sm:px-6">
      <div className="mx-auto flex max-w-7xl flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-sky-500/15 text-sky-400 ring-1 ring-sky-500/30">
              <Radio className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-slate-100">
                GPS Fleet Monitor
              </h1>
              <p className="text-xs text-slate-400">
                Real-Time Telemetry Ingestion & Alert Engine
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${
                apiHealthy === true
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : apiHealthy === false
                    ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
                    : "border-slate-700 bg-slate-900 text-slate-400"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  apiHealthy === true
                    ? "bg-emerald-400"
                    : apiHealthy === false
                      ? "bg-rose-400"
                      : "bg-slate-500"
                }`}
              />
              {apiHealthy === true ? "API Online" : apiHealthy === false ? "API Offline" : "Checking"}
            </span>

            <button
              type="button"
              onClick={onToggleAutoRefresh}
              className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                autoRefresh
                  ? "border-sky-500/40 bg-sky-500/15 text-sky-300"
                  : "border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200"
              }`}
            >
              Auto-Poll: {autoRefresh ? "10s" : "Off"}
            </button>

            <button
              type="button"
              onClick={onRefresh}
              disabled={isRefreshing}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800 disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
              Refresh
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
          {cards.map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.label}
                className={`flex items-center justify-between rounded-xl border px-3.5 py-2.5 ${card.accent}`}
              >
                <div>
                  <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
                    {card.label}
                  </p>
                  <p className="mt-0.5 text-2xl font-bold tabular-nums text-slate-100">
                    {card.value}
                  </p>
                </div>
                <Icon className="h-5 w-5 opacity-80" />
              </div>
            );
          })}
        </div>
      </div>
    </header>
  );
}
