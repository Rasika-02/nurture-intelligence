import { BarChart3, FileStack, FileText, Gauge, Menu, Upload, UserCog, X } from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { api } from "../lib/api";
import type { Health } from "../lib/types";

const NAV = [
  { to: "/", label: "Dashboard", icon: Gauge, end: true },
  { to: "/tenders", label: "Tenders", icon: FileStack },
  { to: "/upload", label: "Upload tender", icon: Upload },
  { to: "/profile", label: "Company profile", icon: UserCog },
  { to: "/evaluation", label: "Evaluation", icon: BarChart3 },
  { to: "/reports", label: "Reports", icon: FileText },
];

export default function Layout() {
  const [open, setOpen] = useState(false);
  const [health, setHealth] = useState<Health | null>(null);
  const [down, setDown] = useState(false);
  const loc = useLocation();
  useEffect(() => setOpen(false), [loc.pathname]);
  useEffect(() => { api.health().then(setHealth).catch(() => setDown(true)); }, []);

  const nav = (
    <nav className="flex flex-col gap-1 px-3">
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end}
          className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${isActive ? "bg-white/10 text-white" : "text-navy-100/80 hover:bg-white/5 hover:text-white"}`}>
          <Icon size={18} /> {label}
        </NavLink>
      ))}
    </nav>
  );
  const brand = (
    <div className="flex items-center gap-3 px-6 py-6">
      <img src="/favicon.svg" className="h-9 w-9" alt="" />
      <div className="leading-tight">
        <p className="text-sm font-bold tracking-wide text-white">NURTURE INTELLIGENCE</p>
        <p className="text-[11px] text-navy-200">Tender bid / no-bid decisions</p>
      </div>
    </div>
  );
  const footer = (
    <div className="mt-auto space-y-1 px-6 py-5 text-[11px] text-navy-200">
      <p className="flex items-center gap-2">
        <span className={`h-2 w-2 rounded-full ${down ? "bg-rose-400" : health ? "bg-emerald-400" : "bg-slate-400"}`} />
        {down ? "Backend offline" : health ? "Backend connected" : "Connecting…"}
      </p>
      {health && <p>AI review: {health.llm_available ? "available" : "off (no API key)"}</p>}
      {health && <p>Dates judged as of {health.as_of}</p>}
    </div>
  );

  return (
    <div className="min-h-screen">
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col bg-navy-900 lg:flex">{brand}{nav}{footer}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-64 flex-col bg-navy-900">
            <button className="absolute right-3 top-3 text-navy-200" onClick={() => setOpen(false)}><X /></button>
            {brand}{nav}{footer}
          </aside>
        </div>
      )}
      <div className="lg:pl-64">
        <div className="sticky top-0 z-20 flex items-center gap-3 border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur lg:hidden">
          <button onClick={() => setOpen(true)} className="text-slate-600"><Menu /></button>
          <span className="text-sm font-bold text-navy-800">NURTURE INTELLIGENCE</span>
        </div>
        <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
