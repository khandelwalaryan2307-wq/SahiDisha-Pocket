"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";
import { api, type Analysis } from "@/lib/api";
import { ErrorBox, RiskBadge } from "./ui";
import type { LatLon, PickMode } from "./MapPicker";

const MapPicker = dynamic(() => import("./MapPicker"), {
  ssr: false,
  loading: () => <div className="grid h-[300px] place-items-center rounded-xl bg-stone-100 text-sm text-slate-500">Loading map…</div>,
});

const TYPE_STYLE: Record<string, string> = {
  engineering: "bg-orange-100 text-orange-800",
  physical: "bg-sky-100 text-sky-800",
  enforcement: "bg-violet-100 text-violet-800",
  measurement: "bg-emerald-100 text-emerald-800",
};
const TYPE_HI: Record<string, string> = {
  engineering: "इंजीनियरिंग",
  physical: "भौतिक उपाय",
  enforcement: "प्रवर्तन",
  measurement: "मापन",
};

function ListenButton({ id, lang, enabled }: { id: string; lang: "en" | "hi"; enabled: boolean | null }) {
  const [state, setState] = useState<"idle" | "loading" | "playing" | "error">("idle");
  const [msg, setMsg] = useState<string | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);

  async function play() {
    if (state === "playing") {
      audio.current?.pause();
      setState("idle");
      return;
    }
    setState("loading");
    setMsg(null);
    try {
      const res = await fetch(api.audioUrl(id, lang));
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail || `Voice failed (${res.status})`);
      }
      const url = URL.createObjectURL(await res.blob());
      audio.current?.pause();
      audio.current = new Audio(url);
      audio.current.onended = () => setState("idle");
      await audio.current.play();
      setState("playing");
    } catch (e) {
      setState("error");
      setMsg((e as Error).message);
    }
  }

  return (
    <span className="inline-flex items-center gap-2">
      <button className="btn-ghost px-3 py-1 text-xs" onClick={play} disabled={state === "loading" || enabled === false} title={enabled === false ? "Add SARVAM_API_KEY to enable" : undefined}>
        {state === "loading" ? "Generating voice…" : state === "playing" ? "■ Stop" : lang === "hi" ? "🔊 सुनें" : "🔊 Listen"}
      </button>
      {msg && <span className="text-xs text-red-700">{msg}</span>}
    </span>
  );
}

export default function RecommendationCard({ analysis, onChange }: { analysis: Analysis; onChange: (a: Analysis) => void }) {
  const rec = analysis.recommendation!;
  const f = rec.facts;
  const [lang, setLang] = useState<"en" | "hi">("en");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [sarvamOn, setSarvamOn] = useState<boolean | null>(null);
  const [editing, setEditing] = useState(false);
  const [camera, setCamera] = useState<LatLon>(analysis.cam_lat != null ? { lat: analysis.cam_lat, lon: analysis.cam_lon! } : null);
  const [uturn, setUturn] = useState<LatLon>(analysis.uturn_lat != null ? { lat: analysis.uturn_lat, lon: analysis.uturn_lon! } : null);
  const [pick, setPick] = useState<PickMode>(camera ? "uturn" : "camera");
  const [shortcut, setShortcut] = useState(analysis.shortcut_m || 150);

  useEffect(() => {
    api.config().then((c) => setSarvamOn(c.sarvam_enabled)).catch(() => setSarvamOn(false));
  }, []);

  async function regenerate(useSarvam: boolean) {
    setBusy(true);
    setError(null);
    try {
      const body: Parameters<typeof api.recommendation>[1] = { use_sarvam: useSarvam, shortcut_m: shortcut };
      if (camera) Object.assign(body, { cam_lat: camera.lat, cam_lon: camera.lon });
      if (uturn) Object.assign(body, { uturn_lat: uturn.lat, uturn_lon: uturn.lon });
      onChange(await api.recommendation(analysis.id, body));
      setEditing(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const copy = async () => {
    await navigator.clipboard.writeText(rec.brief[lang]);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-100 px-5 py-4">
        <div>
          <h2 className="text-base font-semibold">{lang === "hi" ? "सिफ़ारिश: मूल कारण और समाधान" : "Recommendation: root cause and fix"}</h2>
          <p className="text-sm text-slate-500">For the Traffic Police and the road-owning agency (PWD / MCD / NHAI)</p>
        </div>
        <div className="flex items-center gap-2">
          <RiskBadge risk={rec.risk} />
          <div className="flex rounded-xl border border-stone-300 p-0.5 text-sm">
            {(["en", "hi"] as const).map((l) => (
              <button key={l} onClick={() => setLang(l)} className={`rounded-lg px-3 py-1 ${lang === l ? "bg-ink text-white" : "text-slate-600"}`}>
                {l === "en" ? "English" : "हिंदी"}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="grid gap-0 lg:grid-cols-[1fr_1.1fr]">
        <div className="space-y-4 border-b border-stone-100 p-5 lg:border-b-0 lg:border-r">
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded-xl bg-stone-50 p-3">
              <div className="text-xs text-slate-500">Legal route</div>
              <div className="text-lg font-semibold">{f.legal_detour_m != null ? `${f.legal_detour_m} m` : "–"}</div>
            </div>
            <div className="rounded-xl bg-stone-50 p-3">
              <div className="text-xs text-slate-500">Wrong-side shortcut</div>
              <div className="text-lg font-semibold">{f.shortcut_m} m</div>
            </div>
            <div className="rounded-xl bg-red-50 p-3">
              <div className="text-xs text-red-700">Saved by violating</div>
              <div className="text-lg font-semibold text-wrong">{f.distance_saved_by_violating_m != null ? `${f.distance_saved_by_violating_m} m` : "–"}</div>
            </div>
          </div>
          {f.detour_source && <p className="text-xs text-slate-500">Detour source: {f.detour_source}</p>}
          <button className="text-sm font-medium text-brand hover:underline" onClick={() => setEditing(!editing)}>
            {editing ? "Close map" : f.legal_detour_m != null ? "Edit camera / U-turn points" : "Mark camera spot and legal U-turn on the map"}
          </button>
          {editing && (
            <div className="space-y-3">
              <div className="flex gap-2">
                <button className={pick === "camera" ? "btn-primary" : "btn-ghost"} onClick={() => setPick("camera")}>
                  Camera spot
                </button>
                <button className={pick === "uturn" ? "btn-primary" : "btn-ghost"} onClick={() => setPick("uturn")}>
                  Legal U-turn
                </button>
              </div>
              <MapPicker camera={camera} uturn={uturn} mode={pick} onPick={(m, p) => (m === "camera" ? setCamera(p) : setUturn(p))} height={300} />
              <div className="flex items-end gap-3">
                <div>
                  <label className="label">Shortcut length (m)</label>
                  <input type="number" className="input w-32" value={shortcut} onChange={(e) => setShortcut(+e.target.value)} />
                </div>
                <button className="btn-primary" disabled={busy} onClick={() => regenerate(!!sarvamOn)}>
                  {busy ? "Recalculating…" : "Recalculate"}
                </button>
              </div>
            </div>
          )}

          <ol className="space-y-3">
            {rec.actions.map((a, i) => (
              <li key={i} className="flex gap-3">
                <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full bg-ink text-xs font-semibold text-white">{i + 1}</span>
                <div>
                  <span className={`mr-2 rounded-md px-1.5 py-0.5 text-[11px] font-semibold uppercase ${TYPE_STYLE[a.type]}`}>
                    {lang === "hi" ? TYPE_HI[a.type] : a.type}
                  </span>
                  {a.priority === "high" && <span className="rounded-md bg-red-100 px-1.5 py-0.5 text-[11px] font-semibold uppercase text-red-700">{lang === "hi" ? "उच्च प्राथमिकता" : "high priority"}</span>}
                  <p className="mt-1 text-sm text-slate-700">{a[lang]}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>

        <div className="flex flex-col p-5">
          <div className="mb-2 flex items-center justify-between gap-2">
            <span className={`text-xs font-medium ${rec.brief_source === "sarvam" ? "text-emerald-700" : "text-slate-500"}`}>
              {rec.brief_source === "sarvam" ? "✦ Brief written by Sarvam AI (sarvam-105b)" : "Brief from built-in template"}
            </span>
            <span className="flex items-center gap-2">
              <ListenButton id={analysis.id} lang={lang} enabled={sarvamOn} />
              <button className="btn-ghost px-3 py-1 text-xs" onClick={copy}>
                {copied ? "Copied" : "Copy"}
              </button>
            </span>
          </div>
          <pre className="flex-1 whitespace-pre-wrap rounded-xl bg-stone-50 p-4 font-sans text-sm leading-relaxed text-slate-800">{rec.brief[lang]}</pre>
          {rec.sarvam_error && <div className="mt-3"><ErrorBox>Sarvam: {rec.sarvam_error}. Showing the template brief instead.</ErrorBox></div>}
          {error && <div className="mt-3"><ErrorBox>{error}</ErrorBox></div>}
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button className="btn-brand" disabled={busy || !sarvamOn} onClick={() => regenerate(true)}>
              {busy ? "Writing…" : "✦ Regenerate with Sarvam AI"}
            </button>
            {sarvamOn === false && <span className="text-xs text-slate-500">Add SARVAM_API_KEY to backend/.env to enable.</span>}
          </div>
        </div>
      </div>
    </div>
  );
}
