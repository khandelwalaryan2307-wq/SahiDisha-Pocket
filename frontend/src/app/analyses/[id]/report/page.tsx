import { Suspense } from "react";
import ReportView from "@/components/ReportView";

export default function ReportPage() {
  return (
    <Suspense fallback={<div className="card p-10 text-center text-slate-500">Loading report…</div>}>
      <ReportView />
    </Suspense>
  );
}
