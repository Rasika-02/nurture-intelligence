import { FileSearch } from "lucide-react";
import type { Evidence } from "../lib/types";

export function EvidenceChips({ evidence, onPick }: { evidence: Evidence[]; onPick: (e: Evidence) => void }) {
  if (!evidence.length) return <span className="text-xs italic text-slate-400">no quote</span>;
  return (
    <div className="flex flex-wrap gap-1.5">
      {evidence.map((e, i) => (
        <button key={i} onClick={() => onPick(e)} title={e.quote}
          className="group inline-flex max-w-full items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-left text-xs text-slate-600 hover:border-accent-500 hover:bg-accent-50 hover:text-accent-600">
          <FileSearch size={12} className="shrink-0" />
          <span className="font-semibold">p.{e.page}</span>
          <span className="truncate font-mono text-[11px]">“{e.quote.length > 70 ? e.quote.slice(0, 70) + "…" : e.quote}”</span>
        </button>
      ))}
    </div>
  );
}
