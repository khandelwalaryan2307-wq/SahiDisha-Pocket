"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api, type Analysis } from "@/lib/api";
import { ErrorBox, RiskBadge } from "@/components/ui";

const HotspotMap = dynamic(() => import("@/components/HotspotMap"), {
  ssr: false,
  loading: () => <div className="grid h-[560px] place-items-center rounded-2xl bg-stone-100 text-sm text-slate-500">Loading map…</div>,
});

const RISK_RANK = { high: 3, medium: 2, low: 1 } as const;

export default function MapPage() {
  const [items, setItems] = useState<Analysis[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.list().then(setItems).catch((e: Error) => setError(e.message));
  }, []);

  // Latest finished analysis per location that has a camera position
  const spots = useMemo(() => {
    const latest = new Map<string, Analysis>();
    (items || [])
      .filter((a) => a.status === "done" && a.cam_lat != null && a.cam_lon != null)
      .forEach((a) => {
        const k = a.location.toLowerCase();
        const cur = latest.get(k);
        if (!cur || (a.recorded_at || a.created_at) > (cur.recorded_at || cur.created_at)) latest.set(k, a);
      });
    return [...latest.values()].sort(
      (x, y) =>
        RISK_RANK[y.recommendation?.risk || "low"] - RISK_RANK[x.recommendation?.risk || "low"] ||
        (y.summary?.rate_per_hour || 0) - (x.summary?.rate_per_hour || 0),
    );
  }, [items]);

  const missing = (items || []).filter((a) => a.status === "done" && a.cam_lat == null).length;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">City hotspot map</h1>
        <p className="text-slate-600">
          Every analysed spot, sized by wrong-side riders per hour and coloured by risk. A priority list for which road to fix first.
        </p>
      </div>
      {error && <ErrorBox>{error}</ErrorBox>}
      <div className="grid gap-5 lg:grid-cols-[1.7fr_1fr]">
        <HotspotMap spots={spots} />
        <div className="card overflow-hidden">
          <div className="border-b border-stone-100 px-4 py-3 text-sm font-semibold">Fix-first priority list</div>
          {spots.length === 0 && (
            <p className="p-4 text-sm text-slate-500">
              No mapped locations yet. Mark the camera spot when creating an analysis, or later in its recommendation card.
            </p>
          )}
          <ol className="divide-y divide-stone-100">
            {spots.map((a, i) => (
              <li key={a.id}>
                <Link href={`/analyses/${a.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-stone-50">
                  <span className="grid h-6 w-6 place-items-center rounded-full bg-ink text-xs font-semibold text-white">{i + 1}</span>
                  <div className="flex-1">
                    <div className="font-medium">{a.location}</div>
                    <div className="text-xs text-slate-500">
                      {a.summary?.rate_per_hour}/h · {a.summary?.near_misses ?? 0} near-misses
                    </div>
                  </div>
                  {a.recommendation && <RiskBadge risk={a.recommendation.risk} />}
                </Link>
              </li>
            ))}
          </ol>
          {missing > 0 && <p className="border-t border-stone-100 px-4 py-3 text-xs text-slate-500">{missing} analysed spot(s) have no map position yet.</p>}
        </div>
      </div>
    </div>
  );
}
