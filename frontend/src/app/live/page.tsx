"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fmtTime, mediaUrl, uploadAnalysis, type Analysis, type LiveState } from "@/lib/api";
import { ErrorBox, Kpi, ProgressBar } from "@/components/ui";

type Src = "webcam" | "stream" | "replay";

export default function LivePage() {
  const [activeId, setActiveId] = useState<string | null | undefined>(undefined);

  useEffect(() => {
    api
      .liveActive()
      .then((r) => setActiveId(r.id))
      .catch(() => setActiveId(null));
  }, []);

  if (activeId === undefined) return <div className="card p-10 text-center text-slate-500">Loading…</div>;
  return activeId ? <LiveView id={activeId} onNew={() => setActiveId(null)} /> : <LiveStart onStarted={setActiveId} />;
}

/* ------------------------------------------------------------------ start form */
function LiveStart({ onStarted }: { onStarted: (id: string) => void }) {
  const [src, setSrc] = useState<Src>("replay");
  const [location, setLocation] = useState("");
  const [road, setRoad] = useState("");
  const [webcam, setWebcam] = useState("0");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [privacy, setPrivacy] = useState(true);
  const [reuse, setReuse] = useState("");
  const [calib, setCalib] = useState(45);
  const [previous, setPrevious] = useState<Analysis[]>([]);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .list()
      .then((all) => setPrevious(all.filter((a) => a.status === "done")))
      .catch(() => {});
  }, []);

  async function start(e: React.FormEvent) {
    e.preventDefault();
    if (!location.trim()) return setError("Give the location a name.");
    if (src === "replay" && !file) return setError("Choose a video to replay.");
    if (src === "stream" && !url.trim()) return setError("Enter the camera's stream address.");
    setError(null);
    const fd = new FormData();
    fd.append("location", location.trim());
    if (road) fd.append("road", road);
    fd.append("source_type", src);
    if (src === "webcam") fd.append("source", webcam || "0");
    if (src === "stream") fd.append("source", url.trim());
    if (src === "replay" && file) fd.append("video", file);
    fd.append("privacy", String(privacy));
    fd.append("calib_seconds", String(calib));
    if (reuse) fd.append("zones_from", reuse);
    const prev = previous.find((a) => a.id === reuse);
    if (prev?.cam_lat != null) {
      fd.append("cam_lat", String(prev.cam_lat));
      fd.append("cam_lon", String(prev.cam_lon));
    }
    if (prev?.uturn_lat != null) {
      fd.append("uturn_lat", String(prev.uturn_lat));
      fd.append("uturn_lon", String(prev.uturn_lon));
    }
    try {
      setProgress(0);
      const a = await uploadAnalysis(fd, setProgress, "/api/live");
      onStarted(a.id);
    } catch (err) {
      setProgress(null);
      setError((err as Error).message);
    }
  }

  return (
    <form onSubmit={start} className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Live detection</h1>
        <p className="text-slate-600">
          Watch SahiDisha flag wrong-side riders and near-misses as they happen. When you stop, the session becomes a full
          analysis with a report.
        </p>
      </div>

      <section className="card space-y-4 p-5">
        <h2 className="font-semibold">1 · Video source</h2>
        <div className="grid gap-3 md:grid-cols-3">
          {(
            [
              ["replay", "Replay a video in real time", "Best for demos: plays a recorded clip at real speed, as if it were a live camera."],
              ["webcam", "Webcam", "This laptop's camera, or a USB camera pointed at the road."],
              ["stream", "CCTV stream", "An IP camera's RTSP or HTTP address, e.g. rtsp://user:pass@192.168.1.20:554/stream1"],
            ] as const
          ).map(([v, title, desc]) => (
            <label
              key={v}
              className={`cursor-pointer rounded-xl border p-4 transition ${src === v ? "border-ink ring-2 ring-slate-200" : "border-stone-300 hover:bg-stone-50"}`}
            >
              <input type="radio" className="sr-only" checked={src === v} onChange={() => setSrc(v)} />
              <div className="font-medium">{title}</div>
              <div className="mt-1 text-sm text-slate-600">{desc}</div>
            </label>
          ))}
        </div>
        {src === "replay" && (
          <input type="file" accept="video/*" className="input" onChange={(e) => setFile(e.target.files?.[0] || null)} />
        )}
        {src === "webcam" && (
          <div className="max-w-xs">
            <label className="label">Camera number</label>
            <input className="input" value={webcam} onChange={(e) => setWebcam(e.target.value.replace(/\D/g, ""))} />
            <p className="mt-1 text-xs text-slate-500">0 is usually the built-in camera, 1 an external USB camera.</p>
          </div>
        )}
        {src === "stream" && (
          <div>
            <label className="label">Stream address</label>
            <input className="input" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="rtsp://…" />
          </div>
        )}
      </section>

      <section className="card space-y-4 p-5">
        <h2 className="font-semibold">2 · Location and settings</h2>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="label">Location name *</label>
            <input className="input" value={location} onChange={(e) => setLocation(e.target.value)} placeholder="e.g. Rohini Sec-17 service road" />
          </div>
          <div>
            <label className="label">Road</label>
            <input className="input" value={road} onChange={(e) => setRoad(e.target.value)} />
          </div>
          <div>
            <label className="label">Reuse traffic directions from</label>
            <select className="input" value={reuse} onChange={(e) => setReuse(e.target.value)}>
              <option value="">Learn them live (first {calib} s are not judged)</option>
              {previous.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} — {a.location}
                </option>
              ))}
            </select>
            <p className="mt-1 text-xs text-slate-500">Pick an earlier analysis of the same camera view to judge from the very first second.</p>
          </div>
          {!reuse && (
            <div>
              <label className="label">Learning period (seconds)</label>
              <input type="number" min={10} max={300} className="input" value={calib} onChange={(e) => setCalib(+e.target.value)} />
            </div>
          )}
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={privacy} onChange={(e) => setPrivacy(e.target.checked)} />
          Blur faces and likely number-plate areas in the video and snapshots
        </label>
      </section>

      {error && <ErrorBox>{error}</ErrorBox>}
      <div className="flex items-center gap-4">
        <button className="btn-brand px-6 py-2.5" disabled={progress !== null}>
          {progress !== null ? "Starting…" : "▶ Start live detection"}
        </button>
        {progress !== null && src === "replay" && (
          <div className="flex-1">
            <ProgressBar value={progress} />
          </div>
        )}
      </div>
    </form>
  );
}

/* ------------------------------------------------------------------ live view */
function LiveView({ id, onNew }: { id: string; onNew: () => void }) {
  const [st, setSt] = useState<LiveState | null>(null);
  const [stopping, setStopping] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const streamUrl = api.liveStreamUrl(id);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const s = await api.liveState(id);
        if (!alive) return;
        setSt(s);
        setError(null);
        const finished = (s.status === "done" || s.status === "error") && s.analysis_status !== "live";
        if (!finished) timer = setTimeout(poll, 1000);
      } catch (e) {
        if (alive) {
          setError((e as Error).message);
          timer = setTimeout(poll, 2000);
        }
      }
    };
    poll();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [id]);

  async function stop() {
    setStopping(true);
    try {
      await api.liveStop(id);
    } catch (e) {
      setError((e as Error).message);
      setStopping(false);
    }
  }

  const running = st?.status === "running" || st?.status === "starting";
  const finished = (st?.status === "done" || st?.status === "error") && st?.analysis_status !== "live";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">Live detection</h1>
          {running && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-red-600 px-2.5 py-0.5 text-xs font-semibold text-white">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" /> LIVE
            </span>
          )}
        </div>
        <div className="flex gap-2">
          {running && (
            <button className="btn-danger" onClick={stop} disabled={stopping}>
              {stopping ? "Stopping…" : "■ Stop and save"}
            </button>
          )}
          {finished && (
            <>
              <Link href={`/analyses/${id}`} className="btn-brand">
                Open full results →
              </Link>
              <button className="btn-ghost" onClick={onNew}>
                New live session
              </button>
            </>
          )}
        </div>
      </div>

      {error && <ErrorBox>{error}</ErrorBox>}
      {st?.status === "error" && <ErrorBox>{st.message}</ErrorBox>}
      {st?.status === "finishing" && (
        <div className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-2.5 text-sm text-sky-900">Saving the recording and writing the report…</div>
      )}
      {st?.calibrating && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm text-amber-900">
          Learning the legal direction of traffic from cars, buses and trucks… riders are judged once this finishes.
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[1.6fr_1fr]">
        <div className="card overflow-hidden">
          {running || st?.status === "finishing" ? (
            // MJPEG stream: the browser keeps replacing the image as new frames arrive.
            // eslint-disable-next-line @next/next/no-img-element
            <img src={streamUrl} alt="Live annotated video" className="aspect-video w-full bg-black object-contain" />
          ) : (
            <div className="grid aspect-video place-items-center bg-stone-900 text-sm text-stone-300">
              {finished ? "Session ended" : "Connecting…"}
            </div>
          )}
          <div className="flex items-center justify-between px-4 py-2 text-xs text-slate-500">
            <span>{st?.t != null ? `Running for ${fmtTime(st.t)}` : ""}</span>
            <span>{st?.fps ? `${st.fps} frames/s analysed` : ""}</span>
          </div>
        </div>
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <Kpi label="Wrong-side" value={st?.wrong_side ?? 0} tone="wrong" />
            <Kpi label="Near-misses" value={st?.near_misses ?? 0} hint={st?.pedestrian_conflicts ? `${st.pedestrian_conflicts} with pedestrians` : undefined} />
            <Kpi label="Per hour" value={st?.rate_per_hour ?? "–"} hint="after 30 s" />
            <Kpi label="Two-wheelers" value={st?.two_wheelers_judged ?? 0} hint="judged so far" />
          </div>
          <div className="card p-4">
            <div className="mb-2 text-sm font-semibold">Latest wrong-side riders</div>
            {!st?.recent_events?.length && <p className="text-sm text-slate-500">None yet.</p>}
            <ul className="space-y-2">
              {st?.recent_events?.map((e, i) => (
                <li key={`${e.t}-${i}`} className="flex items-center gap-3">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  {e.snapshot_url && <img src={mediaUrl(e.snapshot_url)} alt="" className="h-12 w-20 rounded object-cover" />}
                  <div className="text-sm">
                    <div className="font-medium">
                      <span className="capitalize">{e.cls}</span> at {fmtTime(e.t)}
                    </div>
                    <div className="text-xs text-slate-500">
                      {e.speed_kmh != null ? `~${e.speed_kmh} km/h` : ""}
                      {e.near_miss && (
                        <span className="ml-2 rounded bg-fuchsia-100 px-1.5 py-0.5 font-medium text-fuchsia-800">
                          near-miss with {e.near_miss.with}
                        </span>
                      )}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
