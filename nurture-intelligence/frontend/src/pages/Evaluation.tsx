import { ClipboardCheck } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, Empty, ErrorBox, PageHeader, Skeleton, Stat } from "../components/ui";
import { api } from "../lib/api";
import { FIELD_LABEL } from "../lib/format";
import { useAsync } from "../lib/useAsync";

const pct = (x: number | null | undefined) => (x == null ? "—" : `${Math.round(x * 100)}%`);

export default function Evaluation() {
  const { data, error, loading, reload } = useAsync(() => api.evaluation());
  if (error) return <ErrorBox message={error} retry={reload} />;
  const r = data?.report;
  const chart = r ? Object.entries(r.per_field).filter(([, v]) => v.accuracy != null)
    .map(([k, v]) => ({ name: FIELD_LABEL[k] ?? k, accuracy: Math.round((v.accuracy ?? 0) * 100) })) : [];

  return (
    <>
      <PageHeader title="Evaluation" subtitle="Pipeline output compared with the answer key filled in by hand from the PDFs." />
      {loading ? <Skeleton className="h-64" /> : !r ? (
        <Card>
          <Empty icon={<ClipboardCheck size={22} />} title="No hand-made answer key yet"
            body={<div className="space-y-2 text-left">
              <p>The brief asks for a key made by reading the 8 PDFs yourself, without the pipeline, so this page stays empty until it exists.</p>
              <ol className="list-decimal space-y-1 pl-5">
                <li>Open <code className="font-mono">evaluation/answer_key.csv</code> (one row per bid and field) in Excel.</li>
                <li>For each row write the value, the page and the exact words from the PDF. Write <code>null</code> if the PDF doesn't state it.</li>
                <li>Run <code className="font-mono">python evaluation/check_key.py</code> to catch typos in your quotes.</li>
                <li>Run <code className="font-mono">python evaluation/compare.py</code>, or reload this page.</li>
              </ol>
              <p className="text-xs">{data?.key_exists ? `Key file found, ${data.key_values_filled} values filled.` : "Key file not found."}</p>
            </div>} />
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <Stat label="Overall field accuracy" value={pct(r.overall_accuracy)} icon={<ClipboardCheck size={18} />} />
            <Stat label="Quotes verified on page" value={`${r.quotes.verified}/${r.quotes.total}`} icon={<ClipboardCheck size={18} />} tone="green" />
            <Stat label="Same page as the key" value={`${r.quotes.page_matches_key}/${r.quotes.key_pages}`} icon={<ClipboardCheck size={18} />} tone="blue" />
            <Stat label="Disagreements" value={r.disagreements.length} icon={<ClipboardCheck size={18} />} tone="amber" />
          </div>
          <div className="mt-6 grid gap-6 xl:grid-cols-2">
            <Card title="Accuracy per field">
              <ResponsiveContainer width="100%" height={Math.max(220, chart.length * 26)}>
                <BarChart data={chart} layout="vertical" margin={{ left: 40 }}>
                  <CartesianGrid horizontal={false} stroke="#eef2f6" />
                  <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="name" width={170} tick={{ fontSize: 11 }} />
                  <Tooltip formatter={(v) => `${v}%`} />
                  <Bar dataKey="accuracy" fill="#223f74" radius={[0, 4, 4, 0]} barSize={14} />
                </BarChart>
              </ResponsiveContainer>
            </Card>
            <Card title="Accuracy per tender" pad={false}>
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500"><tr><th className="px-5 py-2.5">Tender</th><th className="px-3">Right</th><th className="px-3">Accuracy</th><th className="px-3">Pipeline</th><th className="px-3">Key</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {Object.entries(r.per_bid).map(([b, v]) => (
                    <tr key={b}><td className="px-5 py-2.5 font-mono text-xs">{b}</td><td className="px-3">{v.right}/{v.total}</td><td className="px-3">{pct(v.accuracy)}</td>
                      <td className="px-3 text-xs">{v.decision_pipeline}</td><td className={`px-3 text-xs ${v.decision_key && v.decision_key !== v.decision_pipeline ? "font-semibold text-rose-600" : ""}`}>{v.decision_key ?? "—"}</td></tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </div>
          <Card className="mt-6" title={`Where the pipeline and the key disagree (${r.disagreements.length})`} pad={false}>
            {!r.disagreements.length ? <Empty title="No disagreements" /> : (
              <ul className="divide-y divide-slate-100">
                {r.disagreements.map((d, i) => (
                  <li key={i} className="grid gap-1 px-5 py-3 text-sm md:grid-cols-[220px_1fr_1fr]">
                    <div><p className="font-mono text-xs">{d.bid}</p><p className="font-medium">{FIELD_LABEL[d.field] ?? d.field}</p>{d.review && <p className="text-xs text-amber-600">free text: check by eye</p>}</div>
                    <p><span className="label mr-2">Pipeline</span>{String(d.pipeline)}</p>
                    <p><span className="label mr-2">Key</span>{d.key}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
    </>
  );
}
