// Typed access to the workbench API. Types come from FastAPI's schema (npm run types), so a change
// on the Python side that the React side doesn't follow fails the type check (Plan 07, D5).
import type { components } from "./schema";

type S = components["schemas"];
export type Meta = S["Meta"];
export type Home = S["Home"];
export type Scene = S["Scene"];
export type Results = S["Results"];
export type Reading = S["Reading"];
export type Preview = S["Preview"];
export type BriefView = S["BriefView"];
export type EvidenceMap = S["EvidenceMap"];
export type Explanation = S["Explanation"];
export type Lane = S["Lane"];
export type Chip = S["Chip"];
export type Row = S["Row"];
export type RunRow = S["RunRow"];
export type Created = S["Created"];
export type CaseIn = S["CaseIn"];
export type Job = S["Job"];
export type Explainer = S["Explainer"];
export type Session = S["Session"];

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...init });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep the status text */
    }
    // A 401 means the workbench wants its access token: the app shows the sign-in screen.
    if (res.status === 401 && path !== "/api/session") window.dispatchEvent(new Event(SIGN_IN));
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export const SIGN_IN = "variant:sign-in";

export const api = {
  meta: () => request<Meta>("/api/meta"),
  session: () => request<Session>("/api/session"),
  signIn: (token: string) => request<Session>("/api/session", { method: "POST", body: JSON.stringify({ token }) }),
  explainer: () => request<Explainer>("/api/explainer"),
  home: () => request<Home>("/api/home"),
  read: (gene: string, text: string, cancer: string, signal?: AbortSignal) =>
    request<Reading>("/api/read", { method: "POST", body: JSON.stringify({ gene, text, cancer }), signal }),
  preview: (gene: string, text: string, cancer: string, signal?: AbortSignal) =>
    request<Preview>("/api/preview", { method: "POST", body: JSON.stringify({ gene, text, cancer }), signal }),
  createCase: (body: CaseIn) => request<Created>("/api/cases", { method: "POST", body: JSON.stringify(body) }),
  rerun: (caseId: string, system: "template" | "agent") =>
    request<Created>(`/api/cases/${encodeURIComponent(caseId)}/runs?system=${system}`, { method: "POST" }),
  job: (id: string) => request<Job>(`/api/jobs/${encodeURIComponent(id)}`),
  addContext: (caseId: string, cancer: string, system: "template" | "agent") =>
    request<Created>(`/api/cases/${encodeURIComponent(caseId)}/context`, {
      method: "POST",
      body: JSON.stringify({ cancer, system }),
    }),
  exportUrl: (id: string | number) => `/api/briefs/${encodeURIComponent(String(id))}/export`,
  library: () => request<RunRow[]>("/api/cases"),
  queue: () => request<RunRow[]>("/api/queue"),
  brief: (id: string) => request<BriefView>(`/api/briefs/${encodeURIComponent(id)}`),
  review: (id: string, decision: "approved" | "rejected", reviewer: string, note: string) =>
    request<BriefView>(`/api/briefs/${encodeURIComponent(id)}/review`, {
      method: "POST",
      body: JSON.stringify({ decision, reviewer, note }),
    }),
};

/** Tell the nav (and anything else) that the review queue may have changed (F-14). */
export const QUEUE_CHANGED = "variant:queue-changed";
export const queueChanged = () => window.dispatchEvent(new Event(QUEUE_CHANGED));
