import { Suspense } from "react";
import AnalysisView from "@/components/AnalysisView";

// The analysis id is only known at request time, so the client view (which reads it
// with useParams) sits inside Suspense, as Cache Components requires.
export default function AnalysisPage() {
  return (
    <Suspense fallback={<div className="card p-10 text-center text-slate-500">Loading…</div>}>
      <AnalysisView />
    </Suspense>
  );
}
