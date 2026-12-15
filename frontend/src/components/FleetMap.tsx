import L from "leaflet";
import { useEffect, useRef } from "react";
import type { DeviceResponse, GeofenceResponse } from "../types/api";
import { formatTimestamp, getDeviceStatus, statusColorHex } from "../utils/format";

interface FleetMapProps {
  devices: DeviceResponse[];
  geofences: GeofenceResponse[];
  selectedDeviceId: string | null;
  focusedGeofence: GeofenceResponse | null;
  pickingLocation: boolean;
  onSelectDevice: (deviceId: string) => void;
  onMapPickLocation: (lat: number, lon: number) => void;
}

export function FleetMap({
  devices,
  geofences,
  selectedDeviceId,
  focusedGeofence,
  pickingLocation,
  onSelectDevice,
  onMapPickLocation,
}: FleetMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const markersLayerRef = useRef<L.LayerGroup | null>(null);
  const geofencesLayerRef = useRef<L.LayerGroup | null>(null);
  const hasFittedBoundsRef = useRef(false);

  const onSelectRef = useRef(onSelectDevice);
  onSelectRef.current = onSelectDevice;

  const pickingRef = useRef(pickingLocation);
  pickingRef.current = pickingLocation;

  const onPickRef = useRef(onMapPickLocation);
  onPickRef.current = onMapPickLocation;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [37.7749, -122.4194],
      zoom: 12,
      zoomControl: true,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
      maxZoom: 19,
    }).addTo(map);

    geofencesLayerRef.current = L.layerGroup().addTo(map);
    markersLayerRef.current = L.layerGroup().addTo(map);

    map.on("click", (ev: L.LeafletMouseEvent) => {
      if (pickingRef.current) {
        onPickRef.current(
          Number(ev.latlng.lat.toFixed(6)),
          Number(ev.latlng.lng.toFixed(6))
        );
      }
    });

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      markersLayerRef.current = null;
      geofencesLayerRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const markersLayer = markersLayerRef.current;
    const geofencesLayer = geofencesLayerRef.current;
    if (!map || !markersLayer || !geofencesLayer) return;

    markersLayer.clearLayers();
    geofencesLayer.clearLayers();

    const boundsPoints: L.LatLngExpression[] = [];

    for (const gf of geofences) {
      boundsPoints.push([gf.center_latitude, gf.center_longitude]);
      L.circle([gf.center_latitude, gf.center_longitude], {
        radius: gf.radius_m,
        color: "#38bdf8",
        weight: 2,
        fillColor: "#0ea5e9",
        fillOpacity: 0.14,
      })
        .bindTooltip(`${gf.name} (${gf.radius_m}m)`, { direction: "top" })
        .addTo(geofencesLayer);
    }

    for (const device of devices) {
      if (device.last_latitude === null || device.last_longitude === null) continue;
      const latlng: L.LatLngExpression = [device.last_latitude, device.last_longitude];
      boundsPoints.push(latlng);

      const status = getDeviceStatus(device);
      const color = statusColorHex(status);
      const isSelected = device.device_id === selectedDeviceId;

      const marker = L.circleMarker(latlng, {
        radius: isSelected ? 10 : 7,
        color: isSelected ? "#ffffff" : "#0f172a",
        weight: isSelected ? 3 : 2,
        fillColor: color,
        fillOpacity: 0.95,
      });

      marker.bindPopup(
        `<div class="text-xs space-y-1">
          <div class="font-semibold text-white">${device.device_id}${device.name ? ` — ${device.name}` : ""}</div>
          <div>Status: <span class="uppercase font-medium">${status}</span></div>
          <div>Speed: ${device.last_speed !== null ? `${device.last_speed.toFixed(1)} km/h` : "—"}</div>
          <div>Ignition: ${device.last_ignition ? "ON" : "OFF"}</div>
          <div>Updated: ${formatTimestamp(device.last_event_at)}</div>
        </div>`,
        { className: "fleet-popup" }
      );

      marker.on("click", () => onSelectRef.current(device.device_id));
      marker.addTo(markersLayer);
    }

    if (!hasFittedBoundsRef.current && boundsPoints.length > 0) {
      map.fitBounds(L.latLngBounds(boundsPoints), { padding: [40, 40], maxZoom: 14 });
      hasFittedBoundsRef.current = true;
    }
  }, [devices, geofences, selectedDeviceId]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !selectedDeviceId) return;
    const device = devices.find((d) => d.device_id === selectedDeviceId);
    if (device && device.last_latitude !== null && device.last_longitude !== null) {
      map.panTo([device.last_latitude, device.last_longitude], { animate: true });
    }
  }, [selectedDeviceId, devices]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focusedGeofence) return;
    map.setView([focusedGeofence.center_latitude, focusedGeofence.center_longitude], 14, {
      animate: true,
    });
  }, [focusedGeofence]);

  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-800 bg-slate-900/70">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5">
        <span className="text-sm font-medium text-white">Live Fleet Map (OpenStreetMap)</span>
        <div className="flex items-center gap-3 text-[11px] text-slate-400">
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Active
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Stationary
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-rose-500" /> Overspeed
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="h-2.5 w-2.5 rounded-full bg-slate-500" /> Inactive
          </span>
        </div>
      </div>

      {pickingLocation && (
        <div className="absolute top-14 left-1/2 z-[500] -translate-x-1/2 rounded-full border border-sky-400/50 bg-sky-950/90 px-3 py-1 text-xs font-medium text-sky-200 shadow-lg">
          Click anywhere on the map to set geofence center coordinates
        </div>
      )}

      <div
        ref={containerRef}
        className={`h-[380px] w-full ${pickingLocation ? "cursor-crosshair" : ""}`}
      />
    </div>
  );
}
