import { Crosshair, MapPin } from "lucide-react";
import { useEffect, useState } from "react";
import type { GeofenceCreate, GeofenceResponse } from "../types/api";

interface GeofencesPanelProps {
  geofences: GeofenceResponse[];
  pickingLocation: boolean;
  pickedCoords: { lat: number; lon: number } | null;
  onTogglePickLocation: () => void;
  onCreateGeofence: (payload: GeofenceCreate) => Promise<void>;
  onFocusGeofence: (gf: GeofenceResponse) => void;
}

export function GeofencesPanel({
  geofences,
  pickingLocation,
  pickedCoords,
  onTogglePickLocation,
  onCreateGeofence,
  onFocusGeofence,
}: GeofencesPanelProps) {
  const [name, setName] = useState("");
  const [lat, setLat] = useState("37.7749");
  const [lon, setLon] = useState("-122.4194");
  const [radius, setRadius] = useState("500");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (pickedCoords) {
      setLat(String(pickedCoords.lat));
      setLon(String(pickedCoords.lon));
    }
  }, [pickedCoords]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const parsedLat = Number(lat);
    const parsedLon = Number(lon);
    const parsedRadius = Number(radius);
    if (!name.trim()) {
      setError("Geofence name is required");
      return;
    }
    if (!Number.isFinite(parsedLat) || !Number.isFinite(parsedLon) || parsedRadius <= 0) {
      setError("Valid coordinates and positive radius are required");
      return;
    }

    setSubmitting(true);
    try {
      await onCreateGeofence({
        name: name.trim(),
        center_latitude: parsedLat,
        center_longitude: parsedLon,
        radius_m: parsedRadius,
      });
      setName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create geofence");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/70">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
        <h2 className="text-sm font-medium text-white">Circular Geofences ({geofences.length})</h2>
        <button
          type="button"
          onClick={onTogglePickLocation}
          className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
            pickingLocation
              ? "border-sky-400 bg-sky-500/20 text-sky-200"
              : "border-slate-700 bg-slate-950 text-slate-300 hover:bg-slate-800"
          }`}
        >
          <Crosshair className="h-3.5 w-3.5" />
          {pickingLocation ? "Click Map..." : "Pick on Map"}
        </button>
      </div>

      <form onSubmit={handleSubmit} className="space-y-2 border-b border-slate-800 px-4 py-3">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
          <input
            type="text"
            placeholder="Zone Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
          />
          <input
            type="number"
            step="any"
            placeholder="Center Lat"
            value={lat}
            onChange={(e) => setLat(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
          />
          <input
            type="number"
            step="any"
            placeholder="Center Lon"
            value={lon}
            onChange={(e) => setLon(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
          />
          <div className="flex gap-2">
            <input
              type="number"
              step="any"
              min="1"
              placeholder="Radius (m)"
              value={radius}
              onChange={(e) => setRadius(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
            />
            <button
              type="submit"
              disabled={submitting}
              className="shrink-0 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-500 disabled:opacity-50"
            >
              {submitting ? "Adding..." : "Create"}
            </button>
          </div>
        </div>
        {error && <p className="text-xs text-rose-400">{error}</p>}
      </form>

      <div className="max-h-[240px] divide-y divide-slate-800/70 overflow-auto">
        {geofences.length === 0 ? (
          <div className="px-4 py-6 text-center text-xs text-slate-500">
            No geofences defined yet.
          </div>
        ) : (
          geofences.map((gf) => (
            <div
              key={gf.id}
              className="flex items-center justify-between px-4 py-2.5 text-xs hover:bg-slate-800/30"
            >
              <div>
                <p className="font-medium text-white">{gf.name}</p>
                <p className="font-mono text-[11px] text-slate-400">
                  {gf.center_latitude.toFixed(5)}, {gf.center_longitude.toFixed(5)} · r={gf.radius_m}m
                </p>
              </div>
              <button
                type="button"
                onClick={() => onFocusGeofence(gf)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-slate-300 hover:bg-slate-800 hover:text-white"
              >
                <MapPin className="h-3 w-3" />
                Focus
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
