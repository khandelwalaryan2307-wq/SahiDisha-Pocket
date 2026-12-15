"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, mediaUrl, type Analysis } from "@/lib/api";
import { ErrorBox, ProgressBar, StatusBadge } from "./ui";
import ZoneEditor from "./ZoneEditor";
import ResultsView from "./ResultsView";

export default function AnalysisView() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [a, setA] = useState<Analysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editLanes, setEditLanes] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setA(await api.get(id));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id]);

  useEffect(() => {
    let alive = true;
    api
      .get(id)
      .then((x) => alive && setA(x))
      .catch((e: Error) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, [id]);

  // Poll while the backend is working
  useEffect(() => {
    if (!a || (a.status !== "queued" && a.status !== "processing" && a.status !== "live")) return;
    const t = setTimeout(load, 2000);
    return () => clearTimeout(t);
  }, [a, load]);

  async function rerun(mode?: "auto") {
    setBusy(true);
    try {
      setA(await api.reprocess(id, mode));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!confirm("Delete this analysis and its files?")) return;
    try {
      await api.remove(id);
      router.push("/");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (error && !a) return <ErrorBox>{error}</ErrorBox>;
  if (!a) return <div className="card p-10 text-center text-slate-500">Loading…</div>;

  const working = a.status === "queued" || a.status === "processing";
  const isFile = !a.source_type || a.source_type === "file";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href="/" className="text-sm text-slate-500 hover:underline">
            ← Dashboard
          </Link>
          <div className="mt-1 flex items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">{a.name}</h1>
            <StatusBadge status={a.status} />
          </div>
          <p className="text-sm text-slate-500">
            {a.location}
            {a.road ? ` · ${a.road}` : ""}
            {a.recorded_at ? ` · recorded ${new Date(a.recorded_at).toLocaleString()}` : ""} · {a.mode === "auto" ? "auto-learned directions" : "manually drawn lanes"}
          </p>
        </div>
        {!working && a.status !== "needs_zones" && a.status !== "live" && !editLanes && (
          <div className="flex flex-wrap gap-2">
            {a.status === "done" && (
              <>
                <Link href={`/analyses/${a.id}/report`} className="btn-brand">
                  Printable report
                </Link>
                <Link href={`/analyses/${a.id}/evaluate`} className="btn-ghost">
                  Check accuracy
                </Link>
              </>
            )}
            {isFile && (
              <>
                <button className="btn-ghost" disabled={busy} onClick={() => setEditLanes(true)}>
                  Draw lanes manually
                </button>
                <button className="btn-ghost" disabled={busy} onClick={() => rerun("auto")}>
                  Re-run (auto)
                </button>
              </>
            )}
            <button className="btn-danger" onClick={remove}>
              Delete
            </button>
          </div>
        )}
      </div>

      {error && <ErrorBox>{error}</ErrorBox>}

      {(a.status === "needs_zones" || editLanes) && (
        <ZoneEditor
          analysis={a}
          onSaved={(n) => {
            setEditLanes(false);
            setA(n);
          }}
          onCancel={editLanes ? () => setEditLanes(false) : undefined}
        />
      )}

      {working && (
        <div className="card grid gap-6 p-6 md:grid-cols-[1fr_1.2fr] md:items-center">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={mediaUrl(a.first_frame_url)} alt="" className="w-full rounded-xl" />
          <div className="space-y-3">
            <h2 className="text-lg font-semibold">Analysing the video…</h2>
            <ProgressBar value={a.progress} />
            <p className="text-sm text-slate-600">
              {Math.round(a.progress * 100)}% · {a.message}
            </p>
            <p className="text-xs text-slate-500">
              Runs on this computer&apos;s CPU. A 10-minute clip usually takes a few minutes. You can leave this page; the dashboard shows progress.
            </p>
          </div>
        </div>
      )}

      {a.status === "live" && (
        <div className="card flex flex-wrap items-center justify-between gap-3 p-6">
          <div>
            <h2 className="font-semibold">This live session is running</h2>
            <p className="text-sm text-slate-600">Results appear here when it is stopped.</p>
          </div>
          <Link href="/live" className="btn-brand">
            Watch live →
          </Link>
        </div>
      )}

      {a.status === "error" && !editLanes && (
        <div className="card space-y-3 p-6">
          <h2 className="font-semibold text-red-700">Processing failed</h2>
          <p className="text-sm text-slate-700">{a.message}</p>
          <div className="flex gap-2">
            {isFile ? (
              <>
                <button className="btn-primary" disabled={busy} onClick={() => rerun()}>
                  Try again
                </button>
                <button className="btn-ghost" onClick={() => setEditLanes(true)}>
                  Draw lanes manually
                </button>
              </>
            ) : (
              <Link href="/live" className="btn-primary">
                Start a new live session
              </Link>
            )}
          </div>
        </div>
      )}

      {a.status === "done" && !editLanes && a.summary && <ResultsView analysis={a} onChange={setA} />}
    </div>
  );
}
