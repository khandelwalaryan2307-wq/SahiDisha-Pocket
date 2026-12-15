"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, fmtTime, mediaUrl, type Analysis, type Evaluation } from "@/lib/api";
import { ErrorBox, Kpi } from "./ui";

export default function EvaluateView() {
  const { id } = useParams<{ id: string }>();
  const [a, setA] = useState<Analysis | null>(null);
  const [marks, setMarks] = useState<number[]>([]);
  const [tol, setTol] = useState(3);
  const [result, setResult] = useState<Evaluation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    let alive = true;
    api.get(id).then((x) => alive && setA(x)).catch((e: Error) => alive && setError(e.message));
    api
      .evaluation(id)
      .then((ev) => {
        if (!alive) return;
        setMarks(ev.marks || []);
        setTol(ev.tolerance_s || 3);
        if (ev.result) setResult(ev);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [id]);

  const mark = useCallback(() => {
    const v = videoRef.current;
    if (!v) return;
    const t = Math.round(v.currentTime * 100) / 100;
    setMarks((m) => (m.some((x) => Math.abs(x - t) < 0.5) ? m : [...m, t].sort((p, q) => p - q)));
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.key === "m" || e.key === "M") && !(e.target instanceof HTMLInputElement)) {
        e.preventDefault();
        mark();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mark]);

  async function calculate() {
    setSaving(true);
    setError(null);
    try {
      setResult(await api.saveEvaluation(id, marks, tol));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  if (error && !a) return <ErrorBox>{error}</ErrorBox>;
  if (!a) return <div className="card p-10 text-center text-slate-500">Loading…</div>;
  const src = mediaUrl(a.clean_video_url || a.output_video_url);
  const r = result?.result;
  const pct = (x: number | null | undefined) => (x == null ? "–" : `${Math.round(x * 100)}%`);

  return (
    <div className="space-y-5">
      <div>
        <Link href={`/analyses/${a.id}`} className="text-sm text-slate-500 hover:underline">
          ← Back to results
        </Link>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight">Accuracy checker</h1>
        <p className="max-w-3xl text-slate-600">
          Watch the video and press <kbd className="rounded border border-stone-300 bg-white px-1.5 font-mono text-xs">M</kbd> (or the button) every
          time <b>you</b> see a two-wheeler riding on the wrong side. The video has no detection boxes, so your count is independent. SahiDisha then
          compares your marks with its own detections to measure precision and recall.
        </p>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1.6fr_1fr]">
        <div className="card overflow-hidden">
          <video ref={videoRef} src={src} controls className="aspect-video w-full bg-black" />
          <div className="flex flex-wrap items-center gap-3 px-4 py-3">
            <button className="btn-brand" onClick={mark}>
              + Mark wrong-side rider here (M)
            </button>
            <span className="text-sm text-slate-500">{marks.length} marked</span>
          </div>
        </div>
        <div className="space-y-4">
          <div className="card p-4">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-sm font-semibold">Your marks</span>
              {marks.length > 0 && (
                <button className="text-xs text-red-600 hover:underline" onClick={() => setMarks([])}>
                  clear all
                </button>
              )}
            </div>
            {marks.length === 0 && <p className="text-sm text-slate-500">None yet.</p>}
            <div className="flex max-h-48 flex-wrap gap-1.5 overflow-y-auto">
              {marks.map((m) => (
                <span key={m} className="inline-flex items-center gap-1 rounded-md bg-stone-100 px-2 py-0.5 text-xs tabular-nums">
                  <button
                    onClick={() => {
                      if (videoRef.current) videoRef.current.currentTime = Math.max(0, m - 1);
                    }}
                    className="hover:underline"
                  >
                    {fmtTime(m)}
                  </button>
                  <button onClick={() => setMarks(marks.filter((x) => x !== m))} className="text-slate-400 hover:text-red-600">
                    ×
                  </button>
                </span>
              ))}
            </div>
            <div className="mt-3 flex items-end gap-2">
              <div>
                <label className="label">Match window (± seconds)</label>
                <input type="number" min={0.5} max={15} step={0.5} className="input w-24" value={tol} onChange={(e) => setTol(+e.target.value)} />
              </div>
              <button className="btn-primary" onClick={calculate} disabled={saving || marks.length === 0}>
                {saving ? "Calculating…" : "Calculate accuracy"}
              </button>
            </div>
          </div>
          {error && <ErrorBox>{error}</ErrorBox>}
          {r && (
            <div className="space-y-3">
              <div className="grid grid-cols-3 gap-2">
                <Kpi label="Precision" value={pct(r.precision)} hint="flags that were real" />
                <Kpi label="Recall" value={pct(r.recall)} hint="real riders caught" />
                <Kpi label="F1" value={pct(r.f1)} />
              </div>
              <div className="card space-y-1 p-4 text-sm">
                <div>
                  ✅ Correct detections: <b>{r.tp}</b>
                </div>
                <div>
                  ⚠️ False alarms (system flagged, you didn&apos;t): <b>{r.fp}</b>
                  {r.unmatched_events.length > 0 && <span className="text-slate-500"> at {r.unmatched_events.map(fmtTime).join(", ")}</span>}
                </div>
                <div>
                  ❌ Missed (you marked, system didn&apos;t): <b>{r.fn}</b>
                  {r.missed_marks.length > 0 && <span className="text-slate-500"> at {r.missed_marks.map(fmtTime).join(", ")}</span>}
                </div>
                <p className="pt-2 text-xs text-slate-500">Use these numbers in your README&apos;s Results section. Check 3–4 different videos for a fair figure.</p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
