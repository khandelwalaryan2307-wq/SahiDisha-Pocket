import { Suspense } from "react";
import EvaluateView from "@/components/EvaluateView";

export default function EvaluatePage() {
  return (
    <Suspense fallback={<div className="card p-10 text-center text-slate-500">Loading…</div>}>
      <EvaluateView />
    </Suspense>
  );
}
