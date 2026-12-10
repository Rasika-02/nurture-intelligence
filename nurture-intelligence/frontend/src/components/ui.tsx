import { AlertTriangle, CheckCircle2, CircleHelp, Inbox, Users, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { DECISION_LABEL } from "../lib/format";
import type { Decision, Meets } from "../lib/types";

const DECISION_STYLE: Record<Decision, string> = {
  bid: "bg-emerald-50 text-emerald-700 ring-emerald-600/20",
  no_bid: "bg-rose-50 text-rose-700 ring-rose-600/20",
  bid_with_partner: "bg-accent-50 text-accent-600 ring-accent-500/25",
  need_more_info: "bg-amber-50 text-amber-700 ring-amber-600/25",
};
const DECISION_ICON: Record<Decision, ReactNode> = {
  bid: <CheckCircle2 size={14} />, no_bid: <XCircle size={14} />, bid_with_partner: <Users size={14} />, need_more_info: <CircleHelp size={14} />,
};

export function DecisionBadge({ d, size = "sm" }: { d: Decision | null; size?: "sm" | "lg" }) {
  if (!d) return <span className="text-xs text-slate-400">Not analysed</span>;
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full font-medium ring-1 ring-inset ${DECISION_STYLE[d]} ${size === "lg" ? "px-3 py-1.5 text-sm" : "px-2 py-0.5 text-xs"}`}>
      {DECISION_ICON[d]} {DECISION_LABEL[d]}
    </span>
  );
}

export function MeetsBadge({ m }: { m: Meets }) {
  const s = { yes: "bg-emerald-50 text-emerald-700", no: "bg-rose-50 text-rose-700", unclear: "bg-amber-50 text-amber-700" }[m];
  const label = { yes: "Meets", no: "Fails", unclear: "Unclear" }[m];
  return <span className={`inline-flex shrink-0 rounded-md px-2 py-0.5 text-xs font-semibold ${s}`}>{label}</span>;
}

export function Card({ title, action, children, className = "", pad = true }:
  { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={`card ${className}`}>
      {title && (
        <header className="flex items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
          {action}
        </header>
      )}
      <div className={pad ? "p-5" : ""}>{children}</div>
    </section>
  );
}

export function Stat({ label, value, hint, icon, tone = "navy" }:
  { label: string; value: ReactNode; hint?: string; icon: ReactNode; tone?: "navy" | "green" | "red" | "blue" | "amber" }) {
  const tones = {
    navy: "bg-navy-50 text-navy-700", green: "bg-emerald-50 text-emerald-700", red: "bg-rose-50 text-rose-700",
    blue: "bg-accent-50 text-accent-600", amber: "bg-amber-50 text-amber-700",
  };
  return (
    <div className="card p-5">
      <div className="flex items-start justify-between">
        <p className="text-sm text-slate-500">{label}</p>
        <span className={`rounded-lg p-2 ${tones[tone]}`}>{icon}</span>
      </div>
      <p className="mt-2 text-3xl font-semibold tracking-tight text-slate-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function Empty({ title, body, action, icon }: { title: string; body?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-3 rounded-full bg-slate-100 p-3 text-slate-400">{icon ?? <Inbox size={22} />}</div>
      <p className="font-medium text-slate-800">{title}</p>
      {body && <div className="mt-1 max-w-md text-sm text-slate-500">{body}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBox({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
      <AlertTriangle size={18} className="mt-0.5 shrink-0" />
      <div className="flex-1">
        <p className="font-medium">Something went wrong</p>
        <p className="mt-0.5 text-rose-700">{message}</p>
        <p className="mt-1 text-xs text-rose-600">Is the backend running? Start it with <code className="font-mono">python serve.py</code>.</p>
      </div>
      {retry && <button className="btn-secondary" onClick={retry}>Retry</button>}
    </div>
  );
}

export function Skeleton({ className }: { className: string }) {
  return <div className={`skeleton ${className}`} />;
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function PLine({ id }: { id: string }) {
  return <span className="inline-flex rounded bg-navy-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-navy-700">{id}</span>;
}
