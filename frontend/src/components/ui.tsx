import type { ReactNode } from "react";
import type { Status } from "@/lib/api";

const STATUS: Record<Status, { label: string; cls: string }> = {
  needs_zones: { label: "Draw lanes", cls: "bg-amber-50 text-amber-800 ring-amber-200" },
  queued: { label: "Queued", cls: "bg-slate-100 text-slate-700 ring-slate-200" },
  processing: { label: "Processing", cls: "bg-sky-50 text-sky-800 ring-sky-200" },
  live: { label: "Live", cls: "bg-red-50 text-red-700 ring-red-200" },
  done: { label: "Done", cls: "bg-emerald-50 text-emerald-800 ring-emerald-200" },
  error: { label: "Error", cls: "bg-red-50 text-red-700 ring-red-200" },
};

export function StatusBadge({ status }: { status: Status }) {
  const s = STATUS[status];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${s.cls}`}>
      {(status === "processing" || status === "live") && (
        <span className={`h-1.5 w-1.5 animate-pulse rounded-full ${status === "live" ? "bg-red-500" : "bg-sky-500"}`} />
      )}
      {s.label}
    </span>
  );
}

const RISK = {
  high: { label: "High risk", cls: "bg-red-600 text-white" },
  medium: { label: "Medium risk", cls: "bg-amber-500 text-white" },
  low: { label: "Low risk", cls: "bg-emerald-600 text-white" },
};

export function RiskBadge({ risk }: { risk: "high" | "medium" | "low" }) {
  const r = RISK[risk];
  return <span className={`rounded-full px-3 py-1 text-xs font-semibold ${r.cls}`}>{r.label}</span>;
}

export function Kpi({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: string; tone?: "wrong" }) {
  return (
    <div className="card p-4">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-1 text-3xl font-semibold tabular-nums ${tone === "wrong" ? "text-wrong" : "text-ink"}`}>
        {value}
      </div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export function ProgressBar({ value }: { value: number }) {
  return (
    <div className="h-2.5 w-full overflow-hidden rounded-full bg-stone-200">
      <div
        className="h-full rounded-full bg-brand transition-[width] duration-700"
        style={{ width: `${Math.max(2, Math.min(100, value * 100))}%` }}
      />
    </div>
  );
}

export function ErrorBox({ children }: { children: ReactNode }) {
  return <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{children}</div>;
}

export function SectionTitle({ title, sub }: { title: string; sub?: string }) {
  return (
    <div className="mb-3">
      <h2 className="text-base font-semibold text-ink">{title}</h2>
      {sub && <p className="text-sm text-slate-500">{sub}</p>}
    </div>
  );
}
