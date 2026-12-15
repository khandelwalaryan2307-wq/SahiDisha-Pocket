"use client";

import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { uploadAnalysis } from "@/lib/api";
import { ErrorBox, ProgressBar } from "@/components/ui";
import type { LatLon, PickMode } from "@/components/MapPicker";

const MapPicker = dynamic(() => import("@/components/MapPicker"), {
  ssr: false,
  loading: () => <div className="grid h-[340px] place-items-center rounded-xl bg-stone-100 text-sm text-slate-500">Loading map…</div>,
});

export default function NewAnalysis() {
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [location, setLocation] = useState("");
  const [road, setRoad] = useState("");
  const [name, setName] = useState("");
  const [recordedAt, setRecordedAt] = useState("");
  const [mode, setMode] = useState<"auto" | "manual">("auto");
  const [camera, setCamera] = useState<LatLon>(null);
  const [uturn, setUturn] = useState<LatLon>(null);
  const [pick, setPick] = useState<PickMode>("camera");
  const [shortcut, setShortcut] = useState(150);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);
  const [privacy, setPrivacy] = useState(true);

  const onPick = (m: PickMode, p: LatLon) => {
    if (m === "camera") {
      setCamera(p);
      if (!uturn) setPick("uturn");
    } else setUturn(p);
  };

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return setError("Choose a video file first.");
    if (!location.trim()) return setError("Give the location a name.");
    setError(null);
    const fd = new FormData();
    fd.append("video", file);
    fd.append("location", location.trim());
    if (road) fd.append("road", road);
    if (name) fd.append("name", name);
    if (recordedAt) fd.append("recorded_at", recordedAt);
    fd.append("mode", mode);
    fd.append("privacy", String(privacy));
    fd.append("shortcut_m", String(shortcut || 150));
    if (camera) {
      fd.append("cam_lat", String(camera.lat));
      fd.append("cam_lon", String(camera.lon));
    }
    if (uturn) {
      fd.append("uturn_lat", String(uturn.lat));
      fd.append("uturn_lon", String(uturn.lon));
    }
    try {
      setProgress(0);
      const a = await uploadAnalysis(fd, setProgress);
      router.push(`/analyses/${a.id}`);
    } catch (err) {
      setProgress(null);
      setError((err as Error).message);
    }
  }

  const uploading = progress !== null;

  return (
    <form onSubmit={submit} className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">New analysis</h1>
        <p className="text-slate-600">Upload footage of one road spot. Processing runs on this computer; nothing leaves it except the routing and Sarvam calls.</p>
      </div>

      <section className="card space-y-4 p-5">
        <h2 className="font-semibold">1 · Video</h2>
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            if (e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);
          }}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition ${
            drag ? "border-brand bg-orange-50" : "border-stone-300 hover:bg-stone-50"
          }`}
        >
          <input
            type="file"
            accept="video/*"
            className="hidden"
            onChange={(e) => e.target.files?.[0] && setFile(e.target.files[0])}
          />
          {file ? (
            <>
              <span className="font-medium">{file.name}</span>
              <span className="text-sm text-slate-500">{(file.size / 1024 / 1024).toFixed(1)} MB · click to change</span>
            </>
          ) : (
            <>
              <span className="font-medium">Drop a video here or click to choose</span>
              <span className="mt-1 text-sm text-slate-500">
                MP4 / MOV · film from a foot overbridge or pavement, camera steady, 10–15 minutes works best
              </span>
            </>
          )}
        </label>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label">Location name *</label>
            <input className="input" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Rohini Sec-17 service road" />
            <p className="mt-1 text-xs text-slate-500">Use the same name for a later re-recording to get a before/after comparison.</p>
          </div>
          <div>
            <label className="label">Road</label>
            <input className="input" value={road} onChange={(e) => setRoad(e.target.value)} placeholder="e.g. Outer Ring Road" />
          </div>
          <div>
            <label className="label">Recording started at</label>
            <input type="datetime-local" className="input" value={recordedAt} onChange={(e) => setRecordedAt(e.target.value)} />
          </div>
          <div>
            <label className="label">Title (optional)</label>
            <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Before median gap" />
          </div>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={privacy} onChange={(e) => setPrivacy(e.target.checked)} />
          Privacy: blur faces and likely number-plate areas in the output video and snapshots
        </label>
      </section>

      <section className="card space-y-4 p-5">
        <h2 className="font-semibold">2 · How should the legal direction be set?</h2>
        <div className="grid gap-3 md:grid-cols-2">
          {(
            [
              ["auto", "Learn it automatically (recommended)", "Watches the first 90 seconds. Cars, buses and trucks almost never go wrong-side, so their flow sets the legal direction in each part of the frame."],
              ["manual", "I'll draw the lanes and arrows", "Best for complex junctions or when the camera sees only a few vehicles. You draw each lane and its legal direction on the first frame."],
            ] as const
          ).map(([v, title, desc]) => (
            <label
              key={v}
              className={`cursor-pointer rounded-xl border p-4 transition ${mode === v ? "border-ink ring-2 ring-slate-200" : "border-stone-300 hover:bg-stone-50"}`}
            >
              <input type="radio" name="mode" className="sr-only" checked={mode === v} onChange={() => setMode(v)} />
              <div className="font-medium">{title}</div>
              <div className="mt-1 text-sm text-slate-600">{desc}</div>
            </label>
          ))}
        </div>
      </section>

      <section className="card space-y-4 p-5">
        <div>
          <h2 className="font-semibold">3 · Root cause: where is the legal U-turn? (optional)</h2>
          <p className="text-sm text-slate-600">
            Mark where you filmed and the nearest legal U-turn. SahiDisha measures the road distance riders avoid by going
            wrong-side. You can also add this later.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={() => setPick("camera")} className={pick === "camera" ? "btn-primary" : "btn-ghost"}>
            ● Set camera spot
          </button>
          <button type="button" onClick={() => setPick("uturn")} className={pick === "uturn" ? "btn-primary" : "btn-ghost"}>
            ● Set legal U-turn
          </button>
          <span className="text-sm text-slate-500">then click on the map</span>
          {(camera || uturn) && (
            <button type="button" className="ml-auto text-sm text-slate-500 underline" onClick={() => { setCamera(null); setUturn(null); setPick("camera"); }}>
              clear
            </button>
          )}
        </div>
        <MapPicker camera={camera} uturn={uturn} mode={pick} onPick={onPick} />
        <div className="max-w-xs">
          <label className="label">Length of the wrong-side shortcut (m)</label>
          <input type="number" min={10} max={2000} className="input" value={shortcut} onChange={(e) => setShortcut(+e.target.value)} />
          <p className="mt-1 text-xs text-slate-500">Roughly how far riders travel on the wrong side.</p>
        </div>
      </section>

      {error && <ErrorBox>{error}</ErrorBox>}

      <div className="flex items-center gap-4">
        <button type="submit" disabled={uploading} className="btn-brand px-6 py-2.5">
          {uploading ? "Uploading…" : mode === "auto" ? "Upload and analyse" : "Upload and draw lanes"}
        </button>
        {uploading && (
          <div className="flex-1">
            <ProgressBar value={progress || 0} />
            <div className="mt-1 text-xs text-slate-500">{Math.round((progress || 0) * 100)}% uploaded</div>
          </div>
        )}
      </div>
    </form>
  );
}
