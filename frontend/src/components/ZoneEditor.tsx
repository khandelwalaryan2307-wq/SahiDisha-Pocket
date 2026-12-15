"use client";

import { useRef, useState } from "react";
import { api, mediaUrl, type Analysis } from "@/lib/api";
import { ErrorBox } from "./ui";

type Draft = { name: string; polygon: number[][]; direction: number[] | null; arrow?: number[][] };
type Step = "polygon" | "arrow" | "idle";

const COLORS = ["#2563eb", "#9333ea", "#0891b2", "#ca8a04", "#db2777", "#4f46e5"];

export default function ZoneEditor({ analysis, onSaved, onCancel }: { analysis: Analysis; onSaved: (a: Analysis) => void; onCancel?: () => void }) {
  const W = analysis.width || 960;
  const H = analysis.height || 540;
  const svgRef = useRef<SVGSVGElement>(null);
  const existing: Draft[] =
    analysis.zones?.filter((z) => z.source === "manual").map((z) => ({ name: z.name, polygon: z.polygon, direction: z.learned ? null : z.direction })) || [];
  const [zones, setZones] = useState<Draft[]>(existing);
  const [step, setStep] = useState<Step>(existing.length ? "idle" : "polygon");
  const [points, setPoints] = useState<number[][]>([]);
  const [arrowStart, setArrowStart] = useState<number[] | null>(null);
  const [hover, setHover] = useState<number[] | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toNorm = (e: React.MouseEvent): number[] => {
    const r = svgRef.current!.getBoundingClientRect();
    return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))];
  };
  const px = (p: number[]) => `${p[0] * W},${p[1] * H}`;

  function click(e: React.MouseEvent) {
    const p = toNorm(e);
    if (step === "polygon") {
      if (points.length >= 3) {
        const f = points[0];
        const close = Math.hypot((p[0] - f[0]) * W, (p[1] - f[1]) * H) < 14;
        if (close) return finishPolygon();
      }
      setPoints([...points, p]);
    } else if (step === "arrow") {
      if (!arrowStart) setArrowStart(p);
      else {
        const dx = (p[0] - arrowStart[0]) * W;
        const dy = (p[1] - arrowStart[1]) * H;
        const n = Math.hypot(dx, dy);
        if (n < 10) return;
        setZones((zs) => zs.map((z, i) => (i === zs.length - 1 ? { ...z, direction: [dx / n, dy / n], arrow: [arrowStart, p] } : z)));
        setArrowStart(null);
        setStep("idle");
      }
    }
  }

  function finishPolygon() {
    if (points.length < 3) return;
    setZones((zs) => [...zs, { name: `Lane ${zs.length + 1}`, polygon: points, direction: null }]);
    setPoints([]);
    setStep("arrow");
  }

  function learnAuto() {
    setArrowStart(null);
    setStep("idle");
  }

  async function save() {
    if (!zones.length) return setError("Draw at least one lane.");
    setSaving(true);
    setError(null);
    try {
      const a = await api.setZones(analysis.id, zones.map(({ name, polygon, direction }) => ({ name, polygon, direction })));
      onSaved(a);
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  }

  const arrowFor = (z: Draft): number[][] | null => {
    if (z.arrow) return z.arrow;
    if (!z.direction) return null;
    const cx = z.polygon.reduce((s, p) => s + p[0], 0) / z.polygon.length;
    const cy = z.polygon.reduce((s, p) => s + p[1], 0) / z.polygon.length;
    const L = Math.min(W, H) * 0.12;
    return [[cx, cy], [cx + (z.direction[0] * L) / W, cy + (z.direction[1] * L) / H]];
  };

  const instruction =
    step === "polygon"
      ? points.length < 3
        ? "Click around one lane / carriageway to outline it (at least 3 points)."
        : "Keep clicking, or click the first point (or ‘Finish lane’) to close it."
      : step === "arrow"
        ? arrowStart
          ? "Now click where legal traffic goes TO."
          : "Draw the legal direction: click where traffic comes FROM, then where it goes TO. Or let it be learned."
        : "Add another lane, or start processing.";

  return (
    <div className="space-y-4">
      <div className="card p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">Draw the lanes and their legal direction</h2>
            <p className="text-sm text-slate-600">{instruction}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {step === "polygon" && (
              <>
                <button className="btn-ghost" onClick={() => setPoints(points.slice(0, -1))} disabled={!points.length}>
                  Undo point
                </button>
                <button className="btn-primary" onClick={finishPolygon} disabled={points.length < 3}>
                  Finish lane
                </button>
              </>
            )}
            {step === "arrow" && (
              <button className="btn-ghost" onClick={learnAuto}>
                Learn this lane&apos;s direction automatically
              </button>
            )}
            {step === "idle" && (
              <button className="btn-ghost" onClick={() => setStep("polygon")}>
                + Add lane
              </button>
            )}
          </div>
        </div>

        <div className="relative mt-4 select-none overflow-hidden rounded-xl bg-black">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={mediaUrl(analysis.first_frame_url)} alt="First frame" className="block w-full" draggable={false} />
          <svg
            ref={svgRef}
            viewBox={`0 0 ${W} ${H}`}
            className={`absolute inset-0 h-full w-full ${step !== "idle" ? "cursor-crosshair" : ""}`}
            onClick={click}
            onMouseMove={(e) => setHover(toNorm(e))}
            onMouseLeave={() => setHover(null)}
          >
            <defs>
              <marker id="arrowhead" markerWidth="5" markerHeight="5" refX="2.5" refY="2.5" orient="auto">
                <path d="M0,0 L5,2.5 L0,5 Z" fill="#22c55e" />
              </marker>
            </defs>
            {zones.map((z, i) => {
              const a = arrowFor(z);
              const c = COLORS[i % COLORS.length];
              return (
                <g key={i}>
                  <polygon points={z.polygon.map(px).join(" ")} fill={c} fillOpacity={0.18} stroke={c} strokeWidth={2.5} />
                  <text x={z.polygon[0][0] * W + 6} y={z.polygon[0][1] * H + 18} fill="white" fontSize={15} fontWeight={600} stroke="black" strokeWidth={3} paintOrder="stroke">
                    {z.name}
                    {!z.direction && " · direction auto"}
                  </text>
                  {a && (
                    <line x1={a[0][0] * W} y1={a[0][1] * H} x2={a[1][0] * W} y2={a[1][1] * H} stroke="#22c55e" strokeWidth={5} markerEnd="url(#arrowhead)" />
                  )}
                </g>
              );
            })}
            {points.length > 0 && (
              <>
                <polyline points={[...points, ...(hover ? [hover] : [])].map(px).join(" ")} fill="none" stroke="#f97316" strokeWidth={2.5} strokeDasharray="6 4" />
                {points.map((p, i) => (
                  <circle key={i} cx={p[0] * W} cy={p[1] * H} r={i === 0 ? 7 : 4.5} fill={i === 0 ? "#f97316" : "white"} stroke="#f97316" strokeWidth={2} />
                ))}
              </>
            )}
            {arrowStart && (
              <>
                <circle cx={arrowStart[0] * W} cy={arrowStart[1] * H} r={6} fill="#22c55e" />
                {hover && (
                  <line x1={arrowStart[0] * W} y1={arrowStart[1] * H} x2={hover[0] * W} y2={hover[1] * H} stroke="#22c55e" strokeWidth={4} strokeDasharray="8 5" markerEnd="url(#arrowhead)" />
                )}
              </>
            )}
          </svg>
        </div>
      </div>

      {zones.length > 0 && (
        <div className="card divide-y divide-stone-100">
          {zones.map((z, i) => (
            <div key={i} className="flex items-center gap-3 px-5 py-3">
              <span className="h-3 w-3 rounded-full" style={{ background: COLORS[i % COLORS.length] }} />
              <input
                className="input max-w-xs"
                value={z.name}
                onChange={(e) => setZones(zones.map((zz, j) => (j === i ? { ...zz, name: e.target.value } : zz)))}
              />
              <span className="text-sm text-slate-500">{z.direction ? "Direction drawn" : "Direction learned from traffic"}</span>
              <button className="ml-auto text-sm text-red-600 hover:underline" onClick={() => setZones(zones.filter((_, j) => j !== i))}>
                Remove
              </button>
            </div>
          ))}
        </div>
      )}

      {error && <ErrorBox>{error}</ErrorBox>}

      <div className="flex gap-2">
        <button className="btn-brand px-6" onClick={save} disabled={saving || !zones.length || step === "polygon" && points.length > 0}>
          {saving ? "Starting…" : "Start detection"}
        </button>
        {onCancel && (
          <button className="btn-ghost" onClick={onCancel}>
            Cancel
          </button>
        )}
      </div>
    </div>
  );
}
