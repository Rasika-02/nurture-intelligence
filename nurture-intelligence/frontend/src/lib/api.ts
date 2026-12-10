import type { Activity, Change, EvalResponse, Health, ProfileLine, ProfileResponse, TenderDetail, TenderSummary } from "./types";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { const j = await res.json(); if (j.detail) msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch { /* not json */ }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}
const json = (method: string, body?: unknown): RequestInit => ({
  method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body),
});

export const api = {
  health: () => call<Health>("/api/health"),
  tenders: () => call<TenderSummary[]>("/api/tenders"),
  tender: (id: string) => call<TenderDetail>(`/api/tenders/${encodeURIComponent(id)}`),
  analyze: (id: string, use_llm = false) =>
    call<{ summary: TenderSummary; changes: Change }>(`/api/tenders/${encodeURIComponent(id)}/analyze`, json("POST", { use_llm })),
  remove: (id: string) => call<{ ok: boolean }>(`/api/tenders/${encodeURIComponent(id)}`, json("DELETE")),
  upload: (files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return call<{ filename: string; id?: string; decision?: string; error?: string }[]>("/api/tenders/upload", { method: "POST", body: fd });
  },
  profile: () => call<ProfileResponse>("/api/profile"),
  saveProfile: (lines: ProfileLine[], comment: string) => call<{ ok: boolean; changes: Change[] }>("/api/profile", json("PUT", { lines, comment })),
  restoreProfile: (id: number) => call<{ ok: boolean; changes: Change[] }>(`/api/profile/restore/${id}`, json("POST")),
  reanalyzeAll: () => call<Change[]>("/api/reanalyze", json("POST")),
  evaluation: () => call<EvalResponse>("/api/evaluation"),
  activity: () => call<Activity[]>("/api/activity"),
};

export const pdfUrl = (id: string) => `/api/tenders/${encodeURIComponent(id)}/pdf`;
export const pageImg = (id: string, page: number, q = "") =>
  `/api/tenders/${encodeURIComponent(id)}/page/${page}.png?q=${encodeURIComponent(q)}`;
export const resultUrl = (id: string) => `/api/tenders/${encodeURIComponent(id)}/result?download=true`;
