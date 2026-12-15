"use client";

// Leaflet map (OpenStreetMap tiles, free) to mark the camera spot and the nearest legal U-turn.
// Loaded with next/dynamic + ssr:false because Leaflet reads `window` on import.
import "leaflet/dist/leaflet.css";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap, useMapEvents } from "react-leaflet";
import { useEffect } from "react";

export type LatLon = { lat: number; lon: number } | null;
export type PickMode = "camera" | "uturn";

const DELHI: [number, number] = [28.6139, 77.209];

function ClickHandler({ mode, onPick }: { mode: PickMode; onPick: (m: PickMode, p: LatLon) => void }) {
  useMapEvents({
    click(e) {
      onPick(mode, { lat: +e.latlng.lat.toFixed(6), lon: +e.latlng.lng.toFixed(6) });
    },
  });
  return null;
}

function FitTo({ camera }: { camera: LatLon }) {
  const map = useMap();
  useEffect(() => {
    if (camera) map.setView([camera.lat, camera.lon], Math.max(map.getZoom(), 16));
    // only when the camera point first appears
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camera === null]);
  return null;
}

export default function MapPicker({
  camera,
  uturn,
  mode,
  onPick,
  height = 340,
}: {
  camera: LatLon;
  uturn: LatLon;
  mode: PickMode;
  onPick: (m: PickMode, p: LatLon) => void;
  height?: number;
}) {
  const center: [number, number] = camera ? [camera.lat, camera.lon] : DELHI;
  return (
    <div className="overflow-hidden rounded-xl border border-stone-300" style={{ height }}>
      <MapContainer center={center} zoom={camera ? 16 : 12} style={{ height: "100%", width: "100%" }}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <ClickHandler mode={mode} onPick={onPick} />
        <FitTo camera={camera} />
        {camera && (
          <CircleMarker center={[camera.lat, camera.lon]} radius={9} pathOptions={{ color: "#c2410c", fillOpacity: 0.9 }}>
            <Tooltip permanent direction="top">Camera spot</Tooltip>
          </CircleMarker>
        )}
        {uturn && (
          <CircleMarker center={[uturn.lat, uturn.lon]} radius={9} pathOptions={{ color: "#16a34a", fillOpacity: 0.9 }}>
            <Tooltip permanent direction="top">Legal U-turn</Tooltip>
          </CircleMarker>
        )}
        {camera && uturn && (
          <Polyline
            positions={[
              [camera.lat, camera.lon],
              [uturn.lat, uturn.lon],
            ]}
            pathOptions={{ color: "#0f172a", dashArray: "6 6", weight: 2 }}
          />
        )}
      </MapContainer>
    </div>
  );
}
