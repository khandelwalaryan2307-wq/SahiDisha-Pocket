"use client";

import "leaflet/dist/leaflet.css";
import Link from "next/link";
import { useEffect } from "react";
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, Tooltip, useMap } from "react-leaflet";
import type { Analysis } from "@/lib/api";

const RISK_COLOR = { high: "#dc2626", medium: "#f59e0b", low: "#16a34a" } as const;

function FitAll({ pts }: { pts: [number, number][] }) {
  const map = useMap();
  useEffect(() => {
    if (pts.length === 1) map.setView(pts[0], 15);
    else if (pts.length > 1) map.fitBounds(pts, { padding: [40, 40], maxZoom: 15 });
  }, [map, pts]);
  return null;
}

export default function HotspotMap({ spots }: { spots: Analysis[] }) {
  const pts = spots.map((a) => [a.cam_lat!, a.cam_lon!] as [number, number]);
  const maxRate = Math.max(1, ...spots.map((a) => a.summary?.rate_per_hour || 0));
  return (
    <div className="h-[560px] overflow-hidden rounded-2xl border border-stone-200">
      <MapContainer center={[28.6139, 77.209]} zoom={11} style={{ height: "100%", width: "100%" }}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <FitAll pts={pts} />
        {spots.map((a) => {
          const risk = a.recommendation?.risk || "low";
          const rate = a.summary?.rate_per_hour || 0;
          const radius = 10 + 22 * Math.sqrt(rate / maxRate);
          return (
            <span key={a.id}>
              {a.uturn_lat != null && (
                <Polyline
                  positions={[
                    [a.cam_lat!, a.cam_lon!],
                    [a.uturn_lat, a.uturn_lon!],
                  ]}
                  pathOptions={{ color: "#0f172a", dashArray: "5 6", weight: 2 }}
                />
              )}
              <CircleMarker
                center={[a.cam_lat!, a.cam_lon!]}
                radius={radius}
                pathOptions={{ color: RISK_COLOR[risk], fillColor: RISK_COLOR[risk], fillOpacity: 0.45, weight: 2 }}
              >
                <Tooltip direction="top">{a.location}</Tooltip>
                <Popup>
                  <div className="min-w-[200px] space-y-1 text-sm">
                    <div className="font-semibold">{a.location}</div>
                    {a.road && <div className="text-slate-500">{a.road}</div>}
                    <div>
                      <b className="text-red-600">{rate}</b> wrong-side riders / hour
                    </div>
                    {a.summary?.near_misses != null && <div>{a.summary.near_misses} near-misses ({a.summary.pedestrian_conflicts || 0} with pedestrians)</div>}
                    {a.recommendation?.facts.distance_saved_by_violating_m != null && (
                      <div>Detour avoided: {a.recommendation.facts.distance_saved_by_violating_m} m</div>
                    )}
                    <div className="capitalize">Risk: {risk}</div>
                    <Link href={`/analyses/${a.id}`} className="font-medium text-orange-700 underline">
                      Open analysis →
                    </Link>
                  </div>
                </Popup>
              </CircleMarker>
            </span>
          );
        })}
      </MapContainer>
    </div>
  );
}
