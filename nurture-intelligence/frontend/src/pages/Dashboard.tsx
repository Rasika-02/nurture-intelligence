import { CheckCircle2, CircleHelp, Clock, FileStack, Target, Upload, Users, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { Card, DecisionBadge, Empty, ErrorBox, PageHeader, PLine, Skeleton, Stat } from "../components/ui";
import { api } from "../lib/api";
import { DECISION_LABEL, isPast, when } from "../lib/format";
import type { Activity, Decision, EvalResponse, TenderSummary } from "../lib/types";
import { useAsync } from "../lib/useAsync";

const COLORS: Record<Decision, string> = { bid: "#059669", bid_with_partner: "#2f7de1", need_more_info: "#d97706", no_bid: "#e11d48" };

export default function Dashboard() {
  const { data, error, loading, reload } = useAsync(() => api.tenders());
  const [acts, setActs] = useState<Activity[]>([]);
  const [ev, setEv] = useState<EvalResponse | null>(null);
  const nav = useNavigate();
  useEffect(() => { api.activity().then(setActs).catch(() => {}); api.evaluation().then(setEv).catch(() => {}); }, []);

  if (error) return <ErrorBox message={error} retry={reload} />;
  const t = data ?? [];
  const count = (d: Decision) => t.filter((x) => x.decision === d).length;
  const dist = (["bid", "bid_with_partner", "need_more_info", "no_bid"] as Decision[])
    .map((d) => ({ name: DECISION_LABEL[d], key: d, value: count(d) })).filter((x) => x.value);
  const groups = new Map<string, TenderSummary[]>();
  t.filter((x) => x.status === "analyzed" && x.category).forEach((x) => groups.set(x.category!, [...(groups.get(x.category!) ?? []), x]));
  const reasons = [...groups.entries()].map(([category, items]) => ({
    category, items, lines: [...new Set(items.flatMap((i) => i.headline_lines.slice(0, 2)))].slice(0, 3),
  })).sort((a, b) => b.items.length - a.items.length || a.category.localeCompare(b.category));
  const maxCount = Math.max(1, ...reasons.map((r) => r.items.length));
  const upcoming = [...t].filter((x) => x.bid_end && !isPast(x.bid_end)).sort((a, b) => (a.bid_end! < b.bid_end! ? -1 : 1)).slice(0, 5);
  const acc = ev?.report?.overall_accuracy;

  return (
    <>
      <PageHeader title="Welcome back" subtitle="First-pass bid / no-bid decisions on GeM drone tenders, with every value traced to a quote in the PDF."
        actions={<Link to="/upload" className="btn-primary"><Upload size={16} /> Upload tender</Link>} />
      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        {loading ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-[120px] rounded-xl" />) : <>
          <Stat label="Tenders analysed" value={t.length} icon={<FileStack size={18} />} />
          <Stat label="Bid" value={count("bid")} icon={<CheckCircle2 size={18} />} tone="green" />
          <Stat label="Bid with partner" value={count("bid_with_partner")} icon={<Users size={18} />} tone="blue" />
          <Stat label="Need more info" value={count("need_more_info")} icon={<CircleHelp size={18} />} tone="amber" hint="Pending human review" />
          <Stat label="No bid" value={count("no_bid")} icon={<XCircle size={18} />} tone="red" />
          <Stat label="Field accuracy" value={acc == null ? "—" : `${Math.round(acc * 100)}%`} icon={<Target size={18} />}
            hint={acc == null ? "Fill the answer key to measure" : "vs hand-made answer key"} />
        </>}
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <Card title="Decision distribution">
          {loading ? <Skeleton className="h-56" /> : !dist.length ? <Empty title="No decisions yet" /> : (
            <div className="flex items-center gap-4">
              <ResponsiveContainer width="55%" height={220}>
                <PieChart>
                  <Pie data={dist} dataKey="value" innerRadius={55} outerRadius={85} paddingAngle={2} stroke="none">
                    {dist.map((d) => <Cell key={d.key} fill={COLORS[d.key]} />)}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
              <ul className="flex-1 space-y-2 text-sm">
                {dist.map((d) => (
                  <li key={d.key} className="flex items-center justify-between">
                    <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: COLORS[d.key] }} />{d.name}</span>
                    <span className="font-semibold">{d.value}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Card>
        <Card title="Main reason behind each decision" className="xl:col-span-2" pad={false}>
          {loading ? <div className="p-5"><Skeleton className="h-56" /></div> : !reasons.length ? <Empty title="No tenders yet" /> : (
            <ul className="divide-y divide-slate-100">
              {reasons.map((g) => (
                <li key={g.category} className="px-5 py-3">
                  <div className="flex items-center gap-3">
                    <span className="w-6 text-right text-lg font-semibold tabular-nums text-slate-900">{g.items.length}</span>
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100">
                      <div className="h-2 rounded-full" style={{ width: `${(g.items.length / maxCount) * 100}%`, background: COLORS[g.items[0].decision ?? "no_bid"] }} />
                    </div>
                    <span className="w-56 shrink-0 text-sm font-medium text-slate-800">{g.category}</span>
                    <span className="flex w-24 shrink-0 justify-end gap-1">{g.lines.map((l) => <PLine key={l} id={l} />)}</span>
                  </div>
                  <div className="ml-9 mt-1.5 flex flex-wrap gap-x-4 gap-y-1">
                    {g.items.map((x) => (
                      <Link key={x.id} to={`/tenders/${x.id}`} className="text-xs text-slate-500 hover:text-navy-700 hover:underline">
                        <span className="font-mono">{x.id.replace("GEM-2026-B-", "")}</span>: {x.headline}
                      </Link>
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-3">
        <Card title="Upcoming bid deadlines" className="xl:col-span-2" pad={false}>
          {!upcoming.length ? <Empty title="No open deadlines" body="Bids whose end date has passed are flagged as possibly out of date." icon={<Clock size={22} />} /> : (
            <ul className="divide-y divide-slate-100">
              {upcoming.map((x: TenderSummary) => (
                <li key={x.id} className="flex cursor-pointer items-center gap-4 px-5 py-3 hover:bg-slate-50" onClick={() => nav(`/tenders/${x.id}`)}>
                  <div className="w-36 shrink-0 text-sm font-medium text-slate-900">{x.bid_end}</div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm text-slate-800">{x.what}</p>
                    <p className="truncate text-xs text-slate-500">{x.id} · {x.buyer}</p>
                  </div>
                  <DecisionBadge d={x.decision} />
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Recent activity" pad={false}>
          {!acts.length ? <Empty title="No activity yet" /> : (
            <ul className="max-h-80 divide-y divide-slate-100 overflow-auto">
              {acts.slice(0, 10).map((a) => (
                <li key={a.id} className="px-5 py-2.5">
                  <p className="text-sm text-slate-800">{a.message}</p>
                  <p className="text-xs text-slate-500">{when(a.at)}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
