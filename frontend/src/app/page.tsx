"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { api, mediaUrl, type Analysis } from "@/lib/api";
import { ErrorBox, Kpi, ProgressBar, StatusBadge } from "@/components/ui";

export default function Dashboard() {
  const [items, setItems] = useState<Analysis[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let alive = true;
    const load = async () => {
      try {
        const data = await api.list();
        if (!alive) return;
        setItems(data);
        setError(null);
        if (data.some((a) => a.status === "queued" || a.status === "processing")) timer = setTimeout(load, 3000);
      } catch (e) {
        if (alive) setError((e as Error).message);
      }
    };
    load();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, []);

  const done = useMemo(() => (items || []).filter((a) => a.status === "done"), [items]);
  const totals = useMemo(() => {
    const wrong = done.reduce((s, a) => s + (a.summary?.wrong_side || 0), 0);
    const secs = done.reduce((s, a) => s + (a.summary?.duration_s || 0), 0);
    return {
      wrong,
      minutes: Math.round(secs / 60),
      locations: new Set(done.map((a) => a.location.toLowerCase())).size,
      rate: secs ? Math.round((wrong / secs) * 3600) : 0,
    };
  }, [done]);

  // Before / after per location: first vs latest recording
  const comparisons = useMemo(() => {
    const groups = new Map<string, Analysis[]>();
    done.forEach((a) => {
      const k = a.location.toLowerCase();
      groups.set(k, [...(groups.get(k) || []), a]);
    });
    return [...groups.values()]
      .filter((g) => g.length >= 2)
      .map((g) => {
        const sorted = [...g].sort((x, y) => (x.recorded_at || x.created_at).localeCompare(y.recorded_at || y.created_at));
        const first = sorted[0].summary?.rate_per_hour || 0;
        const last = sorted[sorted.length - 1].summary?.rate_per_hour || 0;
        return { location: sorted[0].location, first, last, n: g.length, change: first ? ((last - first) / first) * 100 : null };
      });
  }, [done]);

  return (
    <div className="space-y-8">
      <section className="grid gap-6 md:grid-cols-[1.4fr_1fr] md:items-center">
        <div>
          <p className="text-sm font-medium text-brand">Theme 2 · Protecting Two-Wheeler Riders and Pedestrians</p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-ink md:text-4xl">
            Fines treat the symptom.
            <br />
            We find the missing U-turn that causes it.
          </h1>
          <p className="mt-3 max-w-xl text-slate-600">
            Upload ordinary CCTV or phone footage of a road. SahiDisha learns the legal direction of traffic, flags every
            two-wheeler riding wrong-side, and works out the detour riders are avoiding, so the road can be fixed instead
            of only fined.
          </p>
          <div className="mt-5 flex gap-2">
            <Link href="/new" className="btn-brand">
              Analyse a video
            </Link>
          </div>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Kpi label="Wrong-side riders" value={totals.wrong} tone="wrong" hint="across all analyses" />
          <Kpi label="Per hour (avg)" value={totals.rate} hint="wrong-side riders" />
          <Kpi label="Footage analysed" value={`${totals.minutes} min`} />
          <Kpi label="Locations" value={totals.locations} />
        </div>
      </section>

      {error && <ErrorBox>{error}</ErrorBox>}

      {comparisons.length > 0 && (
        <section className="card p-5">
          <h2 className="text-base font-semibold">Before vs after</h2>
          <p className="text-sm text-slate-500">First and latest recording at each location (wrong-side riders per hour).</p>
          <div className="mt-4 grid gap-3 md:grid-cols-3">
            {comparisons.map((c) => (
              <div key={c.location} className="rounded-xl border border-stone-200 p-4">
                <div className="font-medium">{c.location}</div>
                <div className="mt-1 text-sm text-slate-600">
                  {c.first}/h → {c.last}/h <span className="text-slate-400">({c.n} recordings)</span>
                </div>
                {c.change !== null && (
                  <div className={`mt-2 text-2xl font-semibold ${c.change <= 0 ? "text-ok" : "text-wrong"}`}>
                    {c.change > 0 ? "+" : ""}
                    {c.change.toFixed(0)}%
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      <section>
        <h2 className="mb-3 text-base font-semibold">Analyses</h2>
        {items === null && !error && <div className="card p-8 text-center text-slate-500">Loading…</div>}
        {items?.length === 0 && (
          <div className="card p-10 text-center">
            <p className="font-medium">No analyses yet</p>
            <p className="mt-1 text-sm text-slate-500">
              Film 10–15 minutes of a road from a foot overbridge or pavement, then upload it.
            </p>
            <Link href="/new" className="btn-primary mt-4">
              Start the first analysis
            </Link>
          </div>
        )}
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items?.map((a) => (
            <Link key={a.id} href={`/analyses/${a.id}`} className="card group overflow-hidden transition hover:shadow-md">
              <div className="relative aspect-video bg-stone-200">
                {a.first_frame_url && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={mediaUrl(a.flow_preview_url || a.first_frame_url)} alt="" className="h-full w-full object-cover" />
                )}
                <div className="absolute left-2 top-2">
                  <StatusBadge status={a.status} />
                </div>
              </div>
              <div className="p-4">
                <div className="font-medium group-hover:underline">{a.name}</div>
                <div className="text-sm text-slate-500">
                  {a.location}
                  {a.road ? ` · ${a.road}` : ""}
                </div>
                {a.status === "done" && a.summary && (
                  <div className="mt-3 flex gap-4 text-sm">
                    <span>
                      <b className="text-wrong">{a.summary.wrong_side}</b> wrong-side
                    </span>
                    <span>
                      <b>{a.summary.rate_per_hour}</b>/hour
                    </span>
                  </div>
                )}
                {(a.status === "processing" || a.status === "queued") && (
                  <div className="mt-3 space-y-1">
                    <ProgressBar value={a.progress} />
                    <div className="text-xs text-slate-500">{a.message}</div>
                  </div>
                )}
                {a.status === "error" && <div className="mt-2 line-clamp-2 text-xs text-red-700">{a.message}</div>}
              </div>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
