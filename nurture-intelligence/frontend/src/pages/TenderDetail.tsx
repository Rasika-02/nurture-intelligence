import { ArrowLeft, ChevronLeft, ChevronRight, Download, ExternalLink, Loader2, RefreshCw, Sparkles, Trash2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { EvidenceChips } from "../components/Evidence";
import { useToast } from "../components/toast";
import { Card, DecisionBadge, Empty, ErrorBox, MeetsBadge, PLine, Skeleton } from "../components/ui";
import { api, pageImg, pdfUrl, resultUrl } from "../lib/api";
import { DECISION_LABEL, FIELD_LABEL, fmtValue } from "../lib/format";
import type { Evidence, Health, Meets, Result } from "../lib/types";
import { useAsync } from "../lib/useAsync";

const FIELDS: (keyof Result)[] = [
  "bid_number", "what_is_being_bought", "buyer", "bid_end", "quantity_or_contract_period", "estimated_bid_value_inr",
  "emd_amount_inr", "nurture_emd_exempt", "bidder_min_avg_turnover_inr", "oem_min_avg_turnover_inr",
  "years_of_experience_required", "past_performance_percent", "mse_exemption_experience_turnover",
  "startup_exemption_experience_turnover", "local_content_rule", "is_nurture_business",
];

function Viewer({ id, pages, sel, setSel }: { id: string; pages: number; sel: Evidence | null; setSel: (e: Evidence) => void }) {
  const page = sel?.page ?? 1;
  const [loaded, setLoaded] = useState(false);
  useEffect(() => setLoaded(false), [id, page, sel?.quote]);
  const go = (p: number) => setSel({ page: Math.min(Math.max(1, p), pages), quote: "" });
  return (
    <Card pad={false} className="flex flex-col xl:sticky xl:top-6">
      <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-2.5">
        <div className="flex items-center gap-1">
          <button className="btn-ghost px-2" onClick={() => go(page - 1)} disabled={page <= 1}><ChevronLeft size={16} /></button>
          <span className="text-sm text-slate-600">Page
            <input className="mx-1.5 w-12 rounded border border-slate-300 px-1.5 py-0.5 text-center text-sm" value={page}
              onChange={(e) => { const n = parseInt(e.target.value); if (n) go(n); }} /> of {pages}</span>
          <button className="btn-ghost px-2" onClick={() => go(page + 1)} disabled={page >= pages}><ChevronRight size={16} /></button>
        </div>
        <a className="btn-ghost text-xs" href={`${pdfUrl(id)}#page=${page}`} target="_blank" rel="noreferrer"><ExternalLink size={14} /> Original PDF</a>
      </div>
      {sel?.quote && (
        <div className="border-b border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
          <span className="font-semibold">Quote on page {sel.page} (highlighted):</span>
          <span className="ml-1 font-mono">“{sel.quote}”</span>
        </div>
      )}
      <div className="relative max-h-[78vh] min-h-[400px] overflow-auto bg-slate-100 p-3">
        {!loaded && <Skeleton className="absolute inset-3" />}
        <img key={`${page}-${sel?.quote}`} src={pageImg(id, page, sel?.quote ?? "")} alt={`Page ${page}`}
          className={`mx-auto w-full max-w-[760px] bg-white shadow ${loaded ? "" : "opacity-0"}`} onLoad={() => setLoaded(true)} />
      </div>
    </Card>
  );
}

export default function TenderDetail() {
  const { id = "" } = useParams();
  const { data, error, loading, reload, setData } = useAsync(() => api.tender(id), [id]);
  const [tab, setTab] = useState<"decision" | "fields" | "knockouts">("decision");
  const [sel, setSel] = useState<Evidence | null>(null);
  const [busy, setBusy] = useState<"" | "rules" | "ai">("");
  const [filter, setFilter] = useState<"" | Meets>("");
  const [health, setHealth] = useState<Health | null>(null);
  const toast = useToast();
  const nav = useNavigate();
  useEffect(() => { api.health().then(setHealth).catch(() => {}); }, []);
  const r = data?.result;
  const kos = useMemo(() => (r?.knockout_conditions ?? []).filter((k) => !filter || k.nurture_meets_it === filter), [r, filter]);

  const rerun = async (ai: boolean) => {
    setBusy(ai ? "ai" : "rules");
    try {
      const res = await api.analyze(id, ai);
      const c = res.changes;
      toast("success", ai ? "AI review added" : "Re-analysed",
        c.decision_before && c.decision_before !== c.decision_after ? `Decision changed: ${DECISION_LABEL[c.decision_before]} → ${DECISION_LABEL[c.decision_after]}` : "Decision unchanged.");
      const fresh = await api.tender(id);
      setData(fresh);
    } catch (e) { toast("error", "Analysis failed", (e as Error).message); }
    setBusy("");
  };
  const remove = async () => {
    if (!confirm("Remove this uploaded tender from the app? The PDF stays on disk.")) return;
    try { await api.remove(id); toast("success", "Tender removed"); nav("/tenders"); } catch (e) { toast("error", "Could not remove", (e as Error).message); }
  };

  if (error) return <ErrorBox message={error} retry={reload} />;
  if (loading || !data) return <div className="space-y-4"><Skeleton className="h-16" /><div className="grid gap-6 xl:grid-cols-2"><Skeleton className="h-[600px]" /><Skeleton className="h-[600px]" /></div></div>;

  return (
    <>
      <Link to="/tenders" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-navy-700"><ArrowLeft size={15} /> All tenders</Link>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="font-mono text-xl font-semibold text-slate-900">{data.bid_number ?? data.id}</h1>
            <DecisionBadge d={data.decision} size="lg" />
          </div>
          <p className="mt-1.5 max-w-3xl text-sm text-slate-700">{data.what}</p>
          {data.headline && (
            <p className={`mt-2 inline-flex max-w-3xl flex-wrap items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium ${
              data.decision === "bid" ? "bg-emerald-50 text-emerald-800" : data.decision === "no_bid" ? "bg-rose-50 text-rose-800"
              : data.decision === "bid_with_partner" ? "bg-accent-50 text-accent-600" : "bg-amber-50 text-amber-800"}`}>
              <span className="font-semibold">{data.decision === "bid" ? "Why bid:" : data.decision === "bid_with_partner" ? "Plan:" : "Main reason:"}</span>
              {data.headline}
              {data.headline_lines.map((l) => <PLine key={l} id={l} />)}
            </p>
          )}
          <p className="mt-0.5 text-xs text-slate-500">{data.buyer} · {data.pages} pages · {data.filename}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-secondary" onClick={() => rerun(false)} disabled={!!busy}>
            {busy === "rules" ? <Loader2 size={16} className="animate-spin" /> : <RefreshCw size={16} />} Re-analyse</button>
          <button className="btn-secondary" onClick={() => rerun(true)} disabled={!!busy || !health?.llm_available}
            title={health?.llm_available ? "Ask the AI model for a second look; its quotes are verified" : "Set ANTHROPIC_API_KEY to enable"}>
            {busy === "ai" ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />} AI review</button>
          <a className="btn-primary" href={resultUrl(id)}><Download size={16} /> JSON</a>
          {data.source === "upload" && <button className="btn-ghost text-rose-600" onClick={remove}><Trash2 size={16} /></button>}
        </div>
      </div>

      {!r ? <Card><Empty title="Not analysed" body={data.error ?? "Run the analysis to see results."} /></Card> : (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
          <Viewer id={id} pages={data.pages ?? 1} sel={sel} setSel={setSel} />
          <div className="min-w-0">
            <div className="mb-4 flex gap-1 rounded-lg bg-slate-200/60 p-1 text-sm">
              {([["decision", "Decision & reasons"], ["fields", "Extracted fields"], ["knockouts", `Knockout conditions (${r.knockout_conditions.length})`]] as const).map(([k, l]) => (
                <button key={k} onClick={() => setTab(k)} className={`flex-1 rounded-md px-3 py-1.5 font-medium ${tab === k ? "bg-white text-navy-800 shadow-sm" : "text-slate-600 hover:text-slate-900"}`}>{l}</button>
              ))}
            </div>

            {tab === "decision" && (
              <Card>
                <div className="mb-4 flex items-center gap-3">
                  <DecisionBadge d={r.decision} size="lg" />
                  <span className="text-sm text-slate-500">
                    {r.knockout_conditions.filter((k) => k.nurture_meets_it === "no").length} failed ·{" "}
                    {r.knockout_conditions.filter((k) => k.nurture_meets_it === "unclear").length} unclear ·{" "}
                    {r.knockout_conditions.filter((k) => k.nurture_meets_it === "yes").length} met
                  </span>
                </div>
                <ol className="space-y-4">
                  {r.decision_reasons.map((x, i) => (
                    <li key={i} className="rounded-lg border border-slate-200 p-4">
                      <div className="flex gap-3">
                        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-navy-800 text-xs font-semibold text-white">{i + 1}</span>
                        <div className="min-w-0 flex-1 space-y-2">
                          <p className="text-sm text-slate-800">{x.reason}</p>
                          <div className="flex flex-wrap items-center gap-1.5"><span className="text-xs text-slate-500">Profile:</span>{x.profile_lines.map((p) => <PLine key={p} id={p} />)}</div>
                          <EvidenceChips evidence={x.bid_evidence} onPick={setSel} />
                        </div>
                      </div>
                    </li>
                  ))}
                </ol>
              </Card>
            )}

            {tab === "fields" && (
              <Card pad={false}>
                <ul className="divide-y divide-slate-100">
                  {FIELDS.map((f) => {
                    const v = r[f] as { value: unknown; evidence: Evidence[]; note?: string };
                    return (
                      <li key={f} className="grid gap-1 px-5 py-3.5 sm:grid-cols-[200px_minmax(0,1fr)]">
                        <p className="label pt-0.5">{FIELD_LABEL[f]}</p>
                        <div className="min-w-0 space-y-1.5">
                          <p className={`text-sm ${v.value === null ? "italic text-slate-400" : "font-medium text-slate-900"}`}>{fmtValue(f, v.value)}</p>
                          {v.note && <p className="text-xs text-slate-500">{v.note}</p>}
                          <EvidenceChips evidence={v.evidence} onPick={setSel} />
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </Card>
            )}

            {tab === "knockouts" && (
              <Card pad={false}>
                <div className="flex gap-2 border-b border-slate-100 px-5 py-3 text-xs">
                  {([["", "All"], ["no", "Fails"], ["unclear", "Unclear"], ["yes", "Meets"]] as const).map(([k, l]) => (
                    <button key={k} onClick={() => setFilter(k)} className={`rounded-full px-3 py-1 font-medium ${filter === k ? "bg-navy-800 text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200"}`}>{l}</button>
                  ))}
                </div>
                {!kos.length ? <Empty title="Nothing here" /> : (
                  <ul className="divide-y divide-slate-100">
                    {kos.map((k, i) => (
                      <li key={i} className="space-y-2 px-5 py-4">
                        <div className="flex items-start gap-3"><MeetsBadge m={k.nurture_meets_it} /><p className="text-sm font-medium text-slate-900">{k.condition}</p></div>
                        <p className="text-sm text-slate-600">{k.why}</p>
                        <EvidenceChips evidence={k.evidence} onPick={setSel} />
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            )}
          </div>
        </div>
      )}
    </>
  );
}
