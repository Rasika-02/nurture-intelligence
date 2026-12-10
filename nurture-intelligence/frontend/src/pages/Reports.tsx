import { Download, FileArchive, FileJson, FileSpreadsheet, FileText } from "lucide-react";
import { Card, DecisionBadge, Empty, ErrorBox, PageHeader, Skeleton } from "../components/ui";
import { api, resultUrl } from "../lib/api";
import type { Decision } from "../lib/types";
import { useAsync } from "../lib/useAsync";

export default function Reports() {
  const { data, error, loading, reload } = useAsync(() => api.tenders());
  const { data: ev } = useAsync(() => api.evaluation());
  if (error) return <ErrorBox message={error} retry={reload} />;
  const done = (data ?? []).filter((t) => t.status === "analyzed").sort((a, b) => a.id.localeCompare(b.id));
  const big = (href: string, icon: React.ReactNode, title: string, body: string, disabled = false) => (
    <a href={disabled ? undefined : href} className={`card flex items-start gap-4 p-5 transition-colors ${disabled ? "cursor-not-allowed opacity-50" : "hover:border-navy-500"}`}>
      <span className="rounded-lg bg-navy-50 p-2.5 text-navy-700">{icon}</span>
      <div><p className="font-medium text-slate-900">{title}</p><p className="mt-0.5 text-sm text-slate-500">{body}</p></div>
    </a>
  );
  return (
    <>
      <PageHeader title="Reports" subtitle="Download the outputs that go with the submission." />
      <div className="grid gap-4 md:grid-cols-3">
        {big("/api/reports/outputs.zip", <FileArchive size={20} />, "All JSON outputs (.zip)", `${done.length} files in schema.json format`)}
        {big("/api/reports/evaluation.md", <FileText size={20} />, "Evaluation report", ev?.report ? "Accuracy per field and disagreements" : "Available once the answer key is filled", !ev?.report)}
        {big("/api/reports/answer_key.csv", <FileSpreadsheet size={20} />, "Answer key (CSV)", ev?.key_exists ? `${ev.key_values_filled} values filled by hand` : "Not created yet", !ev?.key_exists)}
      </div>
      <Card className="mt-6" title="Individual outputs" pad={false}>
        {loading ? <div className="space-y-2 p-5"><Skeleton className="h-10" /><Skeleton className="h-10" /></div> : !done.length ? <Empty title="No outputs yet" /> : (
          <ul className="divide-y divide-slate-100">
            {done.map((t) => (
              <li key={t.id} className="flex items-center gap-4 px-5 py-3">
                <FileJson size={18} className="text-slate-400" />
                <span className="flex-1 font-mono text-sm">{t.id}.json</span>
                <DecisionBadge d={t.decision as Decision} />
                <a className="btn-secondary py-1.5 text-xs" href={resultUrl(t.id)}><Download size={14} /> Download</a>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
