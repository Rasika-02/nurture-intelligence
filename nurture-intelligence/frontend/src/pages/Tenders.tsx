import { AlertTriangle, ChevronRight, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Card, DecisionBadge, Empty, ErrorBox, PageHeader, Skeleton } from "../components/ui";
import { api } from "../lib/api";
import { DECISION_LABEL, inr, isPast } from "../lib/format";
import type { Decision } from "../lib/types";
import { useAsync } from "../lib/useAsync";

export default function Tenders() {
  const { data, error, loading, reload } = useAsync(() => api.tenders());
  const [q, setQ] = useState("");
  const [dec, setDec] = useState<"" | Decision>("");
  const [biz, setBiz] = useState("");
  const nav = useNavigate();
  const rows = useMemo(() => (data ?? []).filter((t) =>
    (!dec || t.decision === dec) && (!biz || t.is_business === biz) &&
    (!q || `${t.id} ${t.buyer} ${t.what} ${t.filename}`.toLowerCase().includes(q.toLowerCase()))
  ).sort((a, b) => a.id.localeCompare(b.id)), [data, q, dec, biz]);

  return (
    <>
      <PageHeader title="Tenders" subtitle="Every analysed bid. Click a row for fields, quotes, knockouts and the decision."
        actions={<Link to="/upload" className="btn-primary">Upload tender</Link>} />
      {error && <ErrorBox message={error} retry={reload} />}
      <Card pad={false}>
        <div className="flex flex-wrap gap-3 border-b border-slate-100 p-4">
          <div className="relative min-w-[220px] flex-1">
            <Search size={16} className="absolute left-3 top-2.5 text-slate-400" />
            <input className="input pl-9" placeholder="Search bid number, buyer or item…" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <select className="input w-auto" value={dec} onChange={(e) => setDec(e.target.value as Decision | "")}>
            <option value="">All decisions</option>
            {Object.entries(DECISION_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <select className="input w-auto" value={biz} onChange={(e) => setBiz(e.target.value)}>
            <option value="">Any category</option>
            <option value="yes">Nurture's business</option>
            <option value="no">Not Nurture's business</option>
          </select>
        </div>
        {loading ? <div className="space-y-3 p-5">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div> :
          !rows.length ? <Empty title="No tenders match" body="Clear the filters or upload a new bid PDF." /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-5 py-3 font-medium">Tender ID</th>
                    <th className="px-3 py-3 font-medium">What is being bought / buyer</th>
                    <th className="px-3 py-3 font-medium">Bid closes</th>
                    <th className="px-3 py-3 font-medium text-right">EMD</th>
                    <th className="px-3 py-3 font-medium">Main reason</th>
                    <th className="px-3 py-3 font-medium">Decision</th>
                    <th className="px-3 py-3" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.map((t) => (
                    <tr key={t.id} className="cursor-pointer hover:bg-slate-50" onClick={() => nav(`/tenders/${t.id}`)}>
                      <td className="whitespace-nowrap px-5 py-3 font-mono text-xs font-medium text-navy-800">
                        {t.id}{t.source === "upload" && <span className="ml-2 rounded bg-accent-50 px-1.5 py-0.5 font-sans text-[10px] text-accent-600">uploaded</span>}
                      </td>
                      <td className="max-w-[320px] px-3 py-3" title={t.what ?? ""}>
                        <p className="truncate">{t.what ?? t.error ?? "—"}</p>
                        <p className="truncate text-xs text-slate-500">{t.buyer ?? ""}</p>
                      </td>
                      <td className="whitespace-nowrap px-3 py-3">
                        <span className="inline-flex items-center gap-1">{t.bid_end ?? "—"}
                          {isPast(t.bid_end) && <span title={t.bid_end_note ?? ""}><AlertTriangle size={14} className="text-amber-500" /></span>}</span>
                      </td>
                      <td className="whitespace-nowrap px-3 py-3 text-right tabular-nums">{inr(t.emd)}</td>
                      <td className="min-w-[230px] max-w-[320px] px-3 py-3 text-xs text-slate-600">
                        <p className="line-clamp-2" title={t.headline ?? ""}>{t.headline ?? "—"}</p>
                        {!!t.headline_lines.length && <p className="mt-0.5 font-mono text-[10px] text-navy-600">{t.headline_lines.join(" · ")}</p>}
                      </td>
                      <td className="whitespace-nowrap px-3 py-3"><DecisionBadge d={t.decision} /></td>
                      <td className="px-3 py-3 text-slate-400"><ChevronRight size={16} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      </Card>
    </>
  );
}
