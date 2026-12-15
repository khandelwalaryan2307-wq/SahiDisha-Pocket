"use client";

import { useEffect, useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, fmtTime, mediaUrl, type Analysis, type Compare, type EventItem, type Stats } from "@/lib/api";
import { Kpi, RiskBadge, SectionTitle } from "./ui";
import RecommendationCard from "./RecommendationCard";

function bucketFor(duration: number) {
  if (duration <= 180) return 15;
  if (duration <= 900) return 60;
  if (duration <= 3600) return 300;
  return 900;
}

export default function ResultsView({ analysis, onChange }: { analysis: Analysis; onChange: (a: Analysis) => void }) {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [compare, setCompare] = useState<Compare | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const s = analysis.summary!;
  const bucket = bucketFor(analysis.duration);

  useEffect(() => {
    api.events(analysis.id).then(setEvents).catch(() => {});
    api.stats(analysis.id, bucket).then(setStats).catch(() => {});
    api.compare(analysis.location).then(setCompare).catch(() => {});
  }, [analysis.id, analysis.location, bucket]);

  const seek = (t: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = Math.max(0, t - 2);
    v.play().catch(() => {});
    v.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const W = analysis.width || 960;
  const H = analysis.height || 540;
  const rec = analysis.recommendation;

  return (
    <div className="space-y-6">
      {s.duration_s < 300 && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-900">
          Short clip ({fmtTime(s.duration_s)}): the per-hour rate is extrapolated. Record at least 10 minutes for numbers you can report.
        </div>
      )}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Kpi label="Wrong-side riders" value={s.wrong_side} tone="wrong" hint={`in ${fmtTime(s.duration_s)} of video`} />
        <Kpi label="Per hour" value={s.rate_per_hour} hint="at this recording's rate" />
        <Kpi label="Share of two-wheelers" value={`${(s.share * 100).toFixed(1)}%`} hint={`of ${s.two_wheelers_judged} two-wheeler tracks`} />
        <Kpi label="Detour avoided" value={rec?.facts.distance_saved_by_violating_m != null ? `${rec.facts.distance_saved_by_violating_m} m` : "–"} hint={rec?.facts.legal_detour_m ? "by riding wrong-side" : "mark the U-turn to compute"} />
        <div className="card flex flex-col justify-between p-4">
          <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Risk level</div>
          <div className="mt-2">{rec ? <RiskBadge risk={rec.risk} /> : "–"}</div>
          <div className="mt-1 text-xs text-slate-500">from rate and share</div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi
          label="Near-misses"
          value={s.near_misses ?? 0}
          tone={(s.near_misses ?? 0) > 0 ? "wrong" : undefined}
          hint={`${s.near_misses_high ?? 0} serious (time-to-collision < 1 s)`}
        />
        <Kpi label="With pedestrians" value={s.pedestrian_conflicts ?? 0} hint="wrong-side rider came close to a pedestrian" />
        <Kpi label="Typical wrong-side speed" value={s.median_wrong_speed_kmh != null ? `${s.median_wrong_speed_kmh} km/h` : "–"} hint="estimate, ±30%" />
        <a href={`/analyses/${analysis.id}/evaluate`} className="card block p-4 transition hover:shadow-md">
          <div className="text-xs font-medium uppercase tracking-wide text-slate-500">Measured accuracy</div>
          {analysis.evaluation?.result ? (
            <>
              <div className="mt-1 text-3xl font-semibold tabular-nums text-ink">
                {analysis.evaluation.result.precision != null ? `${Math.round(analysis.evaluation.result.precision * 100)}%` : "–"}
                <span className="text-base font-normal text-slate-500"> / </span>
                {analysis.evaluation.result.recall != null ? `${Math.round(analysis.evaluation.result.recall * 100)}%` : "–"}
              </div>
              <div className="mt-1 text-xs text-slate-500">precision / recall vs your hand count →</div>
            </>
          ) : (
            <>
              <div className="mt-1 text-lg font-semibold text-brand">Check it →</div>
              <div className="mt-1 text-xs text-slate-500">count riders by hand to measure accuracy</div>
            </>
          )}
        </a>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
        <div className="card overflow-hidden">
          <video ref={videoRef} src={mediaUrl(analysis.output_video_url)} controls className="aspect-video w-full bg-black" />
          <div className="px-4 py-3 text-sm text-slate-600">
            Annotated output: <span className="font-medium text-wrong">red</span> = wrong-side, <span className="font-medium text-ok">green</span> = correct
            direction, <span className="font-medium text-amber-600">amber</span> = not yet judged, <span className="font-medium text-sky-600">blue</span> =
            pedestrians, <span className="font-medium text-fuchsia-700">NEAR-MISS</span> label = close call, grey = other vehicles.
            {analysis.privacy && " Faces and likely number-plate areas are blurred."}
          </div>
        </div>
        <div className="card overflow-hidden">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={mediaUrl(analysis.flow_preview_url || analysis.first_frame_url)} alt="Learned traffic directions" className="aspect-video w-full object-cover" />
          <div className="px-4 py-3 text-sm text-slate-600">
            <b>What the system learned.</b> Green arrows are the legal direction in each part of the road
            {analysis.mode === "auto" ? ", learned automatically from cars, buses and trucks." : ", as drawn (or learned) per lane."} Areas with no
            arrow had mixed or too little traffic and were not judged.
          </div>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-5">
          <SectionTitle title="When it happens" sub={`Wrong-side riders per ${bucket < 60 ? `${bucket} s` : `${bucket / 60} min`} of video`} />
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stats?.timeline || []} margin={{ left: -20, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e7e5e4" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(v) => [v, "wrong-side riders"]} labelFormatter={(l) => `From ${l}`} />
                <Bar dataKey="count" fill="#dc2626" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5">
          <SectionTitle title="Where riders join and leave the wrong side" sub="Red dots: where each wrong-side run started (purple = it led to a near-miss). Blue: where it ended." />
          <div className="relative overflow-hidden rounded-xl bg-black">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={mediaUrl(analysis.first_frame_url)} alt="" className="block w-full opacity-70" />
            <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 h-full w-full">
              {stats?.points.map((p, i) =>
                p.path && p.path.length > 1 ? (
                  <polyline key={`l${i}`} points={p.path.map((q) => `${q[0] * W},${q[1] * H}`).join(" ")} fill="none" stroke="#ef4444" strokeOpacity={0.55} strokeWidth={4} strokeLinecap="round" />
                ) : null,
              )}
              {stats?.points.map((p, i) => (
                <g key={`p${i}`}>
                  {p.entry && <circle cx={p.entry[0] * W} cy={p.entry[1] * H} r={9} fill={p.near_miss ? "#a21caf" : "#ef4444"} stroke="white" strokeWidth={2} />}
                  {p.exit && <circle cx={p.exit[0] * W} cy={p.exit[1] * H} r={7} fill="#3b82f6" stroke="white" strokeWidth={2} />}
                </g>
              ))}
            </svg>
          </div>
        </div>
      </div>

      {rec && <RecommendationCard analysis={analysis} onChange={onChange} />}

      {compare && compare.analyses.length >= 2 && (
        <div className="card p-5">
          <SectionTitle title={`Before vs after at ${compare.location}`} sub="Wrong-side riders per hour in each recording of this location" />
          <div className="flex flex-wrap items-end gap-6">
            <div className="h-48 min-w-[280px] flex-1">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={compare.analyses.map((c) => ({ name: c.name, rate: c.rate_per_hour }))} margin={{ left: -20 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e7e5e4" />
                  <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="rate" fill="#0f172a" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            {compare.change_pct_first_to_last !== null && (
              <div className="text-center">
                <div className={`text-4xl font-semibold ${compare.change_pct_first_to_last <= 0 ? "text-ok" : "text-wrong"}`}>
                  {compare.change_pct_first_to_last > 0 ? "+" : ""}
                  {compare.change_pct_first_to_last}%
                </div>
                <div className="text-sm text-slate-500">first → latest</div>
              </div>
            )}
          </div>
          {compare.test?.ok && (
            <div className={`mt-4 rounded-xl px-4 py-3 text-sm ${compare.test.significant && compare.test.change_pct! < 0 ? "bg-emerald-50 text-emerald-900" : "bg-stone-50 text-slate-700"}`}>
              <b>{compare.test.verdict}</b>
              <div className="mt-1 text-xs">
                {compare.test.before.count} riders in {Math.round(compare.test.before.hours * 60)} min → {compare.test.after.count} in{" "}
                {Math.round(compare.test.after.hours * 60)} min · p = {compare.test.p_value} · rate ratio {compare.test.rate_ratio} (95% CI{" "}
                {compare.test.ci95[0]}–{compare.test.ci95[1]}) · {compare.test.method}
              </div>
            </div>
          )}
        </div>
      )}

      <div className="card overflow-hidden">
        <div className="flex items-center justify-between px-5 pt-5">
          <SectionTitle title={`Wrong-side events (${events.length})`} sub="Click a row to jump to it in the video" />
          <a href={api.csvUrl(analysis.id)} className="btn-ghost">
            Download CSV
          </a>
        </div>
        {events.length === 0 ? (
          <p className="px-5 pb-5 text-sm text-slate-500">No wrong-side riding was detected in this video.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-stone-50 text-left text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-2">#</th>
                  <th className="px-3 py-2">Snapshot</th>
                  <th className="px-3 py-2">Time</th>
                  <th className="px-3 py-2">Vehicle</th>
                  <th className="px-3 py-2">Speed (est.)</th>
                  <th className="px-3 py-2">Near-miss</th>
                  <th className="px-3 py-2">Wrong-side for</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {events.map((e, i) => (
                  <tr key={e.id} onClick={() => seek(e.t)} className="cursor-pointer hover:bg-orange-50/60">
                    <td className="px-5 py-2 font-medium tabular-nums">{i + 1}</td>
                    <td className="px-3 py-2">
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      {e.snapshot_url && <img src={mediaUrl(e.snapshot_url)} alt="" className="h-14 w-24 rounded-md object-cover" />}
                    </td>
                    <td className="px-3 py-2 tabular-nums">{fmtTime(e.t)}</td>
                    <td className="px-3 py-2 capitalize">{e.cls}</td>
                    <td className="px-3 py-2 tabular-nums">{e.speed_kmh != null ? `~${e.speed_kmh} km/h` : "–"}</td>
                    <td className="px-3 py-2">
                      {e.near_miss ? (
                        <span
                          className={`rounded-md px-1.5 py-0.5 text-xs font-medium ${e.near_miss.severity === "high" ? "bg-red-100 text-red-800" : e.near_miss.severity === "medium" ? "bg-amber-100 text-amber-800" : "bg-stone-100 text-slate-700"}`}
                          title={`gap ${e.near_miss.gap_m} m${e.near_miss.ttc_s != null ? `, time-to-collision ${e.near_miss.ttc_s} s` : ""}`}
                        >
                          {e.near_miss.severity} · {e.near_miss.with}
                          {e.near_miss.ttc_s != null ? ` · ${e.near_miss.ttc_s}s` : ""}
                        </span>
                      ) : (
                        <span className="text-slate-400">–</span>
                      )}
                    </td>
                    <td className="px-3 py-2 tabular-nums">{e.duration_s.toFixed(1)} s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
