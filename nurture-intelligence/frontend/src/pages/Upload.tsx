import { CheckCircle2, FileUp, Loader2, Play, Trash2, XCircle } from "lucide-react";
import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../components/toast";
import { Card, DecisionBadge, PageHeader } from "../components/ui";
import { api } from "../lib/api";
import type { Decision } from "../lib/types";

type Status = "ready" | "uploading" | "done" | "error";
interface Item { file: File; status: Status; id?: string; decision?: Decision; error?: string }

export default function Upload() {
  const [items, setItems] = useState<Item[]>([]);
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const toast = useToast();

  const add = (files: FileList | null) => {
    if (!files) return;
    const pdfs = Array.from(files).filter((f) => f.name.toLowerCase().endsWith(".pdf"));
    if (pdfs.length < files.length) toast("info", "Only PDF files were added");
    setItems((x) => [...x, ...pdfs.map((file) => ({ file, status: "ready" as Status }))]);
  };
  const set = (i: number, patch: Partial<Item>) => setItems((x) => x.map((it, j) => (j === i ? { ...it, ...patch } : it)));

  const start = async () => {
    setBusy(true);
    let ok = 0;
    for (let i = 0; i < items.length; i++) {
      if (items[i].status === "done") continue;
      set(i, { status: "uploading", error: undefined });
      try {
        const [r] = await api.upload([items[i].file]);
        if (r.error) set(i, { status: "error", error: r.error });
        else { set(i, { status: "done", id: r.id, decision: r.decision as Decision }); ok++; }
      } catch (e) {
        set(i, { status: "error", error: (e as Error).message });
      }
    }
    setBusy(false);
    if (ok) toast("success", `Analysed ${ok} tender${ok > 1 ? "s" : ""}`, "Open a result to see the fields, quotes and decision.");
  };
  const pending = items.filter((i) => i.status !== "done").length;
  const done = items.filter((i) => i.status === "done" || i.status === "error").length;

  return (
    <>
      <PageHeader title="Upload tender" subtitle="Drop one or more GeM bid PDFs. Each is read page by page, checked against the company profile and saved as schema JSON." />
      <div className="grid gap-6 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files); }}
            onClick={() => input.current?.click()}
            className={`card flex cursor-pointer flex-col items-center justify-center border-2 border-dashed px-6 py-16 text-center transition-colors ${drag ? "border-accent-500 bg-accent-50" : "border-slate-300 hover:border-navy-500"}`}>
            <div className="mb-3 rounded-full bg-navy-50 p-4 text-navy-700"><FileUp size={28} /></div>
            <p className="font-medium text-slate-900">Drag and drop bid PDFs here</p>
            <p className="mt-1 text-sm text-slate-500">or click to choose files · English and Hindi GeM bid documents · scanned pages are OCR'd</p>
            <input ref={input} type="file" accept="application/pdf,.pdf" multiple className="hidden" onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
          </div>

          {items.length > 0 && (
            <Card className="mt-6" title={`Files (${items.length})`} pad={false}
              action={<div className="flex gap-2">
                <button className="btn-ghost" disabled={busy} onClick={() => setItems([])}><Trash2 size={15} /> Clear</button>
                <button className="btn-primary" disabled={busy || !pending} onClick={start}>
                  {busy ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />} Start analysis
                </button>
              </div>}>
              {busy && <div className="h-1 bg-slate-100"><div className="h-1 bg-accent-500 transition-all" style={{ width: `${(done / items.length) * 100}%` }} /></div>}
              <ul className="divide-y divide-slate-100">
                {items.map((it, i) => (
                  <li key={i} className="flex items-center gap-4 px-5 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-slate-900">{it.file.name}</p>
                      <p className="text-xs text-slate-500">{(it.file.size / 1024).toFixed(0)} KB</p>
                      {it.error && <p className="mt-0.5 text-xs text-rose-600">{it.error}</p>}
                    </div>
                    {it.status === "ready" && <span className="text-xs text-slate-500">Ready</span>}
                    {it.status === "uploading" && <span className="flex items-center gap-1.5 text-xs text-accent-600"><Loader2 size={14} className="animate-spin" /> Reading & analysing…</span>}
                    {it.status === "error" && <span className="flex items-center gap-1.5 text-xs text-rose-600"><XCircle size={14} /> Failed</span>}
                    {it.status === "done" && <>
                      <DecisionBadge d={it.decision ?? null} />
                      <span className="text-emerald-600"><CheckCircle2 size={16} /></span>
                      <Link to={`/tenders/${it.id}`} className="btn-secondary py-1.5 text-xs">Open</Link>
                    </>}
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
        <Card title="What happens to a PDF">
          <ol className="space-y-3 text-sm text-slate-600">
            {[
              ["Read every page", "Text layer with coordinates; OCR when a page has no text."],
              ["Read the bid-details table", "Label → value pairs such as EMD, turnover, experience, bid end."],
              ["Scan the buyer's terms", "Local content, trials, certificates, disqualification clauses."],
              ["Judge against the profile", "Python rules compare each condition with lines P1–P13."],
              ["Check every quote", "Each quote must be found on its page, or it is removed."],
              ["Decide", "Bid, no bid, bid with partner or need more info, with reasons."],
            ].map(([t, d], i) => (
              <li key={i} className="flex gap-3">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-navy-800 text-xs font-semibold text-white">{i + 1}</span>
                <div><p className="font-medium text-slate-800">{t}</p><p className="text-xs text-slate-500">{d}</p></div>
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </>
  );
}
