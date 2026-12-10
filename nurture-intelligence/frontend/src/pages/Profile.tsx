import { ArrowRight, History, Loader2, RotateCcw, Save } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../components/toast";
import { Card, DecisionBadge, Empty, ErrorBox, MeetsBadge, PageHeader, PLine, Skeleton } from "../components/ui";
import { api } from "../lib/api";
import { inr, when } from "../lib/format";
import type { Change, ProfileLine } from "../lib/types";
import { useAsync } from "../lib/useAsync";

const yn = (v: unknown) => (v === true ? "Yes" : v === false ? "No" : v == null ? "—" : String(v));
const fmtDate = (v: unknown) => (typeof v === "string" ? new Date(v).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "—");

/** Turn the parsed profile into readable rows: [label, value, profile line]. */
function understood(p: Record<string, unknown>): [string, string, string][] {
  const turnover = Object.entries((p.turnover as Record<string, number>) ?? {})
    .map(([y, v]) => `FY${Number(y) - 1}-${String(y).slice(2)}: ${inr(v)}`).join("\n");
  const products = ((p.products as { code: string; kind: string; local_content: number | null; type_certificate: boolean | null }[]) ?? [])
    .map((x) => `${x.code}: ${x.kind}, ${x.local_content ?? "?"}% local${x.type_certificate ? ", DGCA TC" : ""}`).join("\n");
  const orders = ((p.orders as { when: string; buyer: string; quantity: number | null; product: string | null; value_inr: number | null }[]) ?? [])
    .map((o) => `${fmtDate(o.when)}: ${o.buyer}${o.quantity ? `, ${o.quantity} × ${o.product}` : ""}${o.value_inr ? `, ${inr(o.value_inr)}` : ""}`);
  return [
    ["Incorporated", fmtDate(p.incorporated), "P1"],
    ["DPIIT startup", `${yn(p.startup)}${p.startup_valid_till ? ` (valid till ${fmtDate(p.startup_valid_till)})` : ""}`, "P2"],
    ["MSE", `${yn(p.mse)}${p.mse_class ? ` (${p.mse_class})` : ""}`, "P3"],
    ["Manufacturer", yn(p.manufacturer), "P3"],
    ["Turnover", turnover || "—", "P4"],
    ["Products", products || "—", "P5"],
    ["Chinese parts", yn(p.chinese_parts), "P6"],
    ["Imported parts from", yn(p.imported_parts), "P6"],
    ["Own LiDAR payload", yn(p.own_lidar), "P7"],
    ["Can fit bought LiDAR", yn(p.can_fit_bought_lidar), "P7"],
    ["Services", ((p.services as string[]) ?? []).join(", ") || "—", "P8"],
    ["Certified pilots", yn(p.pilots), "P8"],
    ["Power-line patrol done", yn(p.powerline_done), "P8"],
    ["Photo / video done", yn(p.photo_video_done), "P8"],
    ["Past government orders", orders.length ? orders.join("\n") : "—", "P9"],
    ["Will not do", ((p.will_not_do as string[]) ?? []).join("; ") || "—", "P10"],
    ["Guarantee limit", inr(p.guarantee_cap_inr as number | null), "P11"],
    ["Works anywhere in India", yn(p.pan_india), "P12"],
    ["Can team with partners", yn(p.can_partner), "P13"],
  ];
}

export default function Profile() {
  const { data, error, loading, reload } = useAsync(() => api.profile());
  const [lines, setLines] = useState<ProfileLine[]>([]);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [changes, setChanges] = useState<Change[] | null>(null);
  const toast = useToast();
  useEffect(() => { if (data) setLines(data.lines); }, [data]);
  const dirty = data && JSON.stringify(lines) !== JSON.stringify(data.lines);

  const show = (c: Change[]) => {
    setChanges(c);
    const n = c.filter((x) => x.decision_before !== x.decision_after).length;
    toast(n ? "info" : "success", "Decisions re-evaluated", n ? `${n} decision${n > 1 ? "s" : ""} changed. See below.` : "No decision changed.");
  };
  const save = async () => {
    setBusy(true);
    try { const r = await api.saveProfile(lines, comment); setComment(""); await reload(); show(r.changes); }
    catch (e) { toast("error", "Could not save", (e as Error).message); }
    setBusy(false);
  };
  const restore = async (vid: number) => {
    if (!confirm("Restore this version of the profile and re-evaluate every tender?")) return;
    setBusy(true);
    try { const r = await api.restoreProfile(vid); await reload(); show(r.changes); }
    catch (e) { toast("error", "Could not restore", (e as Error).message); }
    setBusy(false);
  };
  const recheck = async () => {
    setBusy(true);
    try { show(await api.reanalyzeAll()); } catch (e) { toast("error", "Re-evaluation failed", (e as Error).message); }
    setBusy(false);
  };

  if (error) return <ErrorBox message={error} retry={reload} />;
  const changed = (changes ?? []).filter((c) => c.decision_before !== c.decision_after || c.changed_conditions.length);

  return (
    <>
      <PageHeader title="Company profile" subtitle="The facts every bid is judged against (nurture-test-profile.md). Line ids P1–P13 stay fixed so reasons can cite them."
        actions={<>
          <button className="btn-secondary" onClick={recheck} disabled={busy}><RotateCcw size={16} /> Re-evaluate all</button>
          <button className="btn-primary" onClick={save} disabled={busy || !dirty}>{busy ? <Loader2 size={16} className="animate-spin" /> : <Save size={16} />} Save & re-evaluate</button>
        </>} />

      {changes && (
        <Card className="mb-6" title="What changed after the last save">
          {!changed.length ? <p className="text-sm text-slate-500">No decision or condition changed.</p> : (
            <ul className="space-y-4">
              {changed.map((c) => (
                <li key={c.id} className="rounded-lg border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link to={`/tenders/${c.id}`} className="font-mono text-sm font-semibold text-navy-800 hover:underline">{c.id}</Link>
                    <DecisionBadge d={c.decision_before} /><ArrowRight size={14} className="text-slate-400" /><DecisionBadge d={c.decision_after} />
                  </div>
                  {c.changed_conditions.map((k, i) => (
                    <div key={i} className="mt-2 text-sm">
                      <p className="flex flex-wrap items-center gap-2 font-medium text-slate-800">{k.condition}: <MeetsBadge m={k.before} /><ArrowRight size={12} /><MeetsBadge m={k.after} /></p>
                      <p className="text-slate-600">{k.why}</p>
                    </div>
                  ))}
                  {!!c.reasons?.length && (
                    <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-600">{c.reasons.map((r, i) => <li key={i}>{r.reason} <span className="text-xs text-slate-400">[{r.profile_lines.join(", ")}]</span></li>)}</ul>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      <div className="grid gap-6 xl:grid-cols-3">
        <Card title="Profile facts" className="xl:col-span-2" pad={false}>
          {loading ? <div className="space-y-3 p-5">{Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-12" />)}</div> : (
            <ul className="divide-y divide-slate-100">
              {lines.map((l, i) => (
                <li key={l.id} className="grid gap-2 px-5 py-3.5 sm:grid-cols-[150px_minmax(0,1fr)]">
                  <div className="flex items-start gap-2 pt-1.5"><PLine id={l.id} /><span className="text-sm font-medium text-slate-700">{l.label}</span></div>
                  <textarea className="input min-h-[42px] font-mono text-[13px]" rows={l.text.split("\n").reduce((n, ln) => n + Math.max(1, Math.ceil(ln.length / 56)), 0)}
                    value={l.text} onChange={(e) => setLines((x) => x.map((y, j) => (j === i ? { ...y, text: e.target.value } : y)))} />
                </li>
              ))}
            </ul>
          )}
          <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 px-5 py-3">
            <input className="input flex-1" placeholder="What changed? (saved in the history)" value={comment} onChange={(e) => setComment(e.target.value)} />
            {dirty && <span className="text-xs text-amber-600">Unsaved changes</span>}
            <button className="btn-secondary" disabled={!dirty || busy} onClick={() => data && setLines(data.lines)}>Discard</button>
          </div>
        </Card>
        <div className="space-y-6">
          <Card title="What the rules understood">
            {!data ? <Skeleton className="h-64" /> : (
              <dl className="space-y-2 text-sm">
                {understood(data.parsed).map(([k, v, line]) => {
                  const multi = v.includes("\n") || v.length > 40;
                  return (
                    <div key={k} className={`gap-3 border-b border-slate-50 pb-1.5 ${multi ? "space-y-1" : "flex items-start justify-between"}`}>
                      <dt className="flex shrink-0 items-center gap-1.5 text-slate-500"><PLine id={line} /> {k}</dt>
                      <dd className={`min-w-0 whitespace-pre-line text-[13px] font-medium leading-5 text-slate-800 ${multi ? "pl-7" : "text-right"}`}>{v}</dd>
                    </div>
                  );
                })}
                <p className="pt-1 text-xs text-slate-500">Check this after editing a fact: if a value here did not change, reword the line.</p>
              </dl>
            )}
          </Card>
          <Card title={<span className="flex items-center gap-2"><History size={16} /> Change history</span>} pad={false}>
            {!data?.history.length ? <Empty title="No history" /> : (
              <ul className="max-h-80 divide-y divide-slate-100 overflow-auto">
                {data.history.map((h, i) => (
                  <li key={h.id} className="flex items-center gap-3 px-5 py-2.5">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm text-slate-800">{h.comment || "Saved"}</p>
                      <p className="text-xs text-slate-500">{when(h.saved_at)}{i === 0 && " · current"}</p>
                    </div>
                    {i > 0 && <button className="btn-ghost py-1 text-xs" disabled={busy} onClick={() => restore(h.id)}>Restore</button>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
