import { CheckCircle2, Info, X, XCircle } from "lucide-react";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

type Kind = "success" | "error" | "info";
interface Toast { id: number; kind: Kind; title: string; body?: string }
const Ctx = createContext<(kind: Kind, title: string, body?: string) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((kind: Kind, title: string, body?: string) => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, kind, title, body }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 5000);
  }, []);
  const icon = { success: <CheckCircle2 className="text-emerald-600" size={18} />, error: <XCircle className="text-rose-600" size={18} />, info: <Info className="text-accent-600" size={18} /> };
  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-50 flex w-80 flex-col gap-2">
        {items.map((t) => (
          <div key={t.id} className="card pointer-events-auto flex items-start gap-3 p-3.5 shadow-lg">
            {icon[t.kind]}
            <div className="flex-1 text-sm">
              <p className="font-medium text-slate-900">{t.title}</p>
              {t.body && <p className="mt-0.5 text-slate-500">{t.body}</p>}
            </div>
            <button className="text-slate-400 hover:text-slate-600" onClick={() => setItems((x) => x.filter((i) => i.id !== t.id))}>
              <X size={16} />
            </button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
export const useToast = () => useContext(Ctx);
