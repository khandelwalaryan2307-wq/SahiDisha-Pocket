"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, fmtTime, mediaUrl, type Analysis, type Compare, type EventItem } from "@/lib/api";
import { ErrorBox } from "./ui";

const RISK_HI = { high: "उच्च", medium: "मध्यम", low: "निम्न" } as const;
const TYPE_HI: Record<string, string> = { engineering: "इंजीनियरिंग", physical: "भौतिक उपाय", enforcement: "प्रवर्तन", measurement: "मापन" };

export default function ReportView() {
  const { id } = useParams<{ id: string }>();
  const [a, setA] = useState<Analysis | null>(null);
  const [events, setEvents] = useState<EventItem[]>([]);
  const [compare, setCompare] = useState<Compare | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    api
      .get(id)
      .then((x) => {
        if (!alive) return;
        setA(x);
        api.compare(x.location).then((c) => alive && setCompare(c)).catch(() => {});
      })
      .catch((e: Error) => alive && setError(e.message));
    api.events(id).then((e) => alive && setEvents(e)).catch(() => {});
    return () => {
      alive = false;
    };
  }, [id]);

  if (error) return <ErrorBox>{error}</ErrorBox>;
  if (!a) return <div className="card p-10 text-center text-slate-500">Loading report…</div>;
  if (a.status !== "done" || !a.summary || !a.recommendation) return <ErrorBox>The report is ready once processing has finished.</ErrorBox>;

  const s = a.summary;
  const r = a.recommendation;
  const f = r.facts;
  const W = a.width || 960;
  const H = a.height || 540;
  const shown = [...events].sort((x, y) => (y.near_miss ? 1 : 0) - (x.near_miss ? 1 : 0)).slice(0, 6);
  const ev = a.evaluation?.result;
  const today = new Date().toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });

  return (
    <div className="mx-auto max-w-[820px] space-y-6 bg-white p-8 text-[13px] leading-relaxed text-slate-800 shadow-sm print:p-0 print:shadow-none">
      <div className="flex items-center justify-between print:hidden">
        <Link href={`/analyses/${a.id}`} className="text-sm text-slate-500 hover:underline">
          ← Back to results
        </Link>
        <button className="btn-brand" onClick={() => window.print()}>
          Print / Save as PDF
        </button>
      </div>

      <header className="flex items-start justify-between border-b-2 border-ink pb-4">
        <div>
          <div className="text-xs font-semibold uppercase tracking-widest text-brand">SahiDisha · Road safety evidence report</div>
          <h1 className="mt-1 text-2xl font-bold text-ink">Wrong-side two-wheeler riding at {a.location}</h1>
          <div className="text-slate-600">
            {a.road ? `${a.road} · ` : ""}
            {a.recorded_at ? `Recorded ${new Date(a.recorded_at).toLocaleString("en-IN")} · ` : ""}
            {fmtTime(s.duration_s)} of footage · Report date {today}
          </div>
        </div>
        <div className={`rounded-lg px-3 py-2 text-center text-white ${r.risk === "high" ? "bg-red-600" : r.risk === "medium" ? "bg-amber-500" : "bg-emerald-600"}`}>
          <div className="text-[10px] uppercase">Risk</div>
          <div className="text-lg font-bold capitalize">{r.risk}</div>
        </div>
      </header>

      <section className="avoid-break grid grid-cols-4 gap-2 text-center">
        {[
          ["Wrong-side riders", s.wrong_side],
          ["Per hour", s.rate_per_hour],
          ["Share of two-wheelers", `${(s.share * 100).toFixed(1)}%`],
          ["Near-misses", `${s.near_misses ?? 0}`],
          ["With pedestrians", `${s.pedestrian_conflicts ?? 0}`],
          ["Typical speed (est.)", s.median_wrong_speed_kmh != null ? `${s.median_wrong_speed_kmh} km/h` : "–"],
          ["Legal detour", f.legal_detour_m != null ? `${f.legal_detour_m} m` : "–"],
          ["Saved by violating", f.distance_saved_by_violating_m != null ? `${f.distance_saved_by_violating_m} m` : "–"],
        ].map(([k, v]) => (
          <div key={k as string} className="rounded-lg border border-stone-200 p-2">
            <div className="text-[10px] uppercase tracking-wide text-slate-500">{k}</div>
            <div className="text-lg font-semibold text-ink">{v}</div>
          </div>
        ))}
      </section>

      <section className="avoid-break grid grid-cols-2 gap-3">
        <figure>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={mediaUrl(a.flow_preview_url || a.first_frame_url)} alt="" className="w-full rounded-md border border-stone-200" />
          <figcaption className="mt-1 text-[11px] text-slate-500">Legal direction of traffic (green arrows), learned or drawn.</figcaption>
        </figure>
        <figure>
          <div className="relative overflow-hidden rounded-md border border-stone-200">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={mediaUrl(a.first_frame_url)} alt="" className="block w-full opacity-70" />
            <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 h-full w-full">
              {events.map((e) =>
                e.path && e.path.length > 1 ? (
                  <polyline key={`l${e.id}`} points={e.path.map((q) => `${q[0] * W},${q[1] * H}`).join(" ")} fill="none" stroke="#ef4444" strokeOpacity={0.6} strokeWidth={5} />
                ) : null,
              )}
              {events.map((e) => e.entry && <circle key={`c${e.id}`} cx={e.entry[0] * W} cy={e.entry[1] * H} r={9} fill={e.near_miss ? "#a21caf" : "#ef4444"} stroke="white" strokeWidth={2} />)}
            </svg>
          </div>
          <figcaption className="mt-1 text-[11px] text-slate-500">Wrong-side paths. Dots: where riders joined the wrong side (purple = near-miss).</figcaption>
        </figure>
      </section>

      <section className="avoid-break">
        <h2 className="mb-2 text-base font-bold text-ink">Recommended actions</h2>
        <ol className="list-decimal space-y-1.5 pl-5">
          {r.actions.map((x, i) => (
            <li key={i}>
              <b className="uppercase text-slate-600">[{x.type}{x.priority === "high" ? ", high priority" : ""}]</b> {x.en}
            </li>
          ))}
        </ol>
      </section>

      {shown.length > 0 && (
        <section className="avoid-break">
          <h2 className="mb-2 text-base font-bold text-ink">Evidence snapshots</h2>
          <div className="grid grid-cols-3 gap-2">
            {shown.map((e) => (
              <figure key={e.id} className="text-[11px]">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {e.snapshot_url && <img src={mediaUrl(e.snapshot_url)} alt="" className="aspect-[4/3] w-full rounded object-cover" />}
                <figcaption className="mt-0.5 text-slate-600">
                  {fmtTime(e.t)} · <span className="capitalize">{e.cls}</span>
                  {e.speed_kmh != null ? ` · ~${e.speed_kmh} km/h` : ""}
                  {e.near_miss ? ` · near-miss with ${e.near_miss.with} (${e.near_miss.severity})` : ""}
                </figcaption>
              </figure>
            ))}
          </div>
          {a.privacy && <p className="mt-1 text-[11px] text-slate-500">Faces and likely number-plate areas are blurred for privacy.</p>}
        </section>
      )}

      {compare?.test?.ok && (
        <section className="avoid-break rounded-lg border border-stone-200 p-3">
          <h2 className="mb-1 text-base font-bold text-ink">Before vs after at this location</h2>
          <p>
            {compare.test.before.rate_per_hour}/h → {compare.test.after.rate_per_hour}/h ({compare.test.change_pct}% change), p = {compare.test.p_value},
            rate ratio {compare.test.rate_ratio} (95% CI {compare.test.ci95[0]}–{compare.test.ci95[1]}). <b>{compare.test.verdict}</b>
          </p>
        </section>
      )}

      <section className="avoid-break">
        <h2 className="mb-2 text-base font-bold text-ink">Brief for the authority</h2>
        <pre className="whitespace-pre-wrap rounded-lg bg-stone-50 p-3 font-sans text-[12.5px]">{r.brief.en}</pre>
      </section>

      <section className="break-before-page space-y-3" lang="hi">
        <h2 className="text-base font-bold text-ink">हिंदी सारांश</h2>
        <p>
          {a.location} पर {f.video_minutes} मिनट की फुटेज में {s.wrong_side} दोपहिया सवार गलत दिशा में चलते पाए गए (लगभग {s.rate_per_hour} प्रति घंटा)।
          जोखिम स्तर: <b>{RISK_HI[r.risk]}</b>।
        </p>
        <ol className="list-decimal space-y-1.5 pl-5">
          {r.actions.map((x, i) => (
            <li key={i}>
              <b className="text-slate-600">[{TYPE_HI[x.type]}]</b> {x.hi}
            </li>
          ))}
        </ol>
        <pre className="whitespace-pre-wrap rounded-lg bg-stone-50 p-3 font-sans text-[12.5px]">{r.brief.hi}</pre>
      </section>

      <section className="avoid-break space-y-1 text-[11.5px] text-slate-600">
        <h2 className="text-sm font-bold text-ink">Method and limitations</h2>
        <p>
          Vehicles are detected with YOLOv8n and tracked with ByteTrack. The legal direction of each part of the road is
          {a.mode === "auto" ? " learned automatically from the flow of cars, buses and trucks" : " drawn by the analyst"}; a two-wheeler is
          flagged when it moves more than 120° against that direction for about half a second. Near-misses use time-to-collision
          (under 1.5 s is serious) and distance; speeds use the vehicle&apos;s own size as a ruler. Speeds and distances are
          single-camera estimates (roughly ±30%).
          {f.detour_source ? ` Detour distance: ${f.detour_source}.` : ""}
        </p>
        {ev && (
          <p>
            <b>Measured accuracy on this video:</b> precision {ev.precision != null ? `${Math.round(ev.precision * 100)}%` : "–"}, recall{" "}
            {ev.recall != null ? `${Math.round(ev.recall * 100)}%` : "–"} against {ev.tp + ev.fn} riders counted by hand.
          </p>
        )}
      </section>

      <footer className="avoid-break grid grid-cols-2 gap-8 border-t border-stone-300 pt-6 text-[12px]">
        <div>
          Prepared by: ______________________
          <div className="mt-4">Date: ____________</div>
        </div>
        <div>
          Submitted to: Traffic Police / PWD / Municipal Corporation
          <div className="mt-4">Signature: ______________________</div>
        </div>
      </footer>
    </div>
  );
}
