import { z } from "zod";

export const roles = [
  ["admin", "Administrator"],
  ["compliance", "Compliance Analyst"],
  ["security", "Security Analyst"],
  ["finance", "Finance Employee"],
  ["employee", "General Employee"],
  ["auditor", "External Auditor"],
] as const;

export type Role = (typeof roles)[number][0];
export type Mode = "lexical" | "semantic" | "hybrid";

export const querySchema = z.object({
  query: z.string().trim().min(2, "Enter at least two characters.").max(500),
  mode: z.enum(["lexical", "semantic", "hybrid"]),
  top_k: z.number().int().min(1).max(20),
  filters: z.object({ status: z.string().optional(), department: z.string().optional(), historical: z.boolean().optional(), as_of: z.string().optional() }),
  rerank: z.boolean(),
});

export interface Source {
  id: string;
  title: string;
  filename: string;
  type: string;
  department: string;
  owner?: string;
  policy_key?: string;
  version: string;
  status: string;
  effective_date?: string;
  review_date?: string;
  confidentiality: string;
  roles: Role[];
  content_hash?: string;
}

export interface Chunk {
  id: string;
  text: string;
  page?: number | null;
  section: string;
  start?: number;
  end?: number;
  version: string;
  roles: Role[];
  suspicious: boolean;
}

export interface Hit {
  document_id: string;
  chunk_id: string;
  title: string;
  text: string;
  excerpt?: string;
  quote?: string;
  page?: number | null;
  section: string;
  version: string;
  rank: number;
  retrieval_rank: number;
  lexical_score?: number | null;
  semantic_score?: number | null;
  relevance?: number;
  fused_rank?: number | null;
  verified?: boolean;
}

export interface Answer {
  hits: Hit[];
  mode: Mode;
  reranking?: string;
  filtered_count?: number;
  fallback_reason?: string | null;
  answer?: string;
  citations?: Hit[];
  sufficient?: boolean;
  generation_mode?: string;
  limitations?: string[] | string;
  trace_id?: string;
}

export interface Control {
  id: string;
  title: string;
  domain: string;
  owner: string;
  severity: string;
  status: string;
  evidence: string[];
  missing: string[];
  description?: string;
}

export interface Finding {
  id: string;
  control_id: string;
  title: string;
  category: string;
  severity: string;
  evidence: string[];
  missing: string[];
  recommended_action: string;
  review_status?: string;
  owner: string;
}

export interface Conflict {
  id: string;
  title: string;
  key: string;
  scope: string;
  severity: string;
  policy_a: string | Source;
  policy_b: string | Source;
  excerpt_a: string;
  excerpt_b: string;
  recommended_action?: string;
}

export interface Review {
  id: string;
  finding_id?: string;
  title?: string;
  category?: string;
  status: string;
  owner?: string;
  due_date?: string;
  reason?: string;
  history?: Record<string, unknown>[];
  evidence?: string[];
  missing?: string[];
  recommended_action?: string;
}

export interface Assessment {
  id?: string;
  controls: Control[];
  findings: Finding[];
  conflicts: Conflict[];
  steps: unknown[];
}

export interface Dashboard {
  metrics: {
    documents: number;
    active: number;
    superseded: number;
    overdue: number;
    supported: number;
    missing: number;
    review_required?: number;
    gaps: number;
    conflicts: number;
    pending: number;
  };
  recent?: Record<string, unknown>[];
  retrieval?: Record<string, unknown>;
  capabilities?: Record<string, unknown>;
  citation_verification?: { valid: number; total: number };
}

export type RecordData = Record<string, unknown>;

export class RequestError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export function demoSession() {
  const existing = window.localStorage.getItem("complianceiq-session");
  if (existing) return existing;
  const id = window.crypto.randomUUID();
  window.localStorage.setItem("complianceiq-session", id);
  return id;
}

export async function request<T>(path: string, role: Role, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Demo-Role", role);
  headers.set("X-Demo-Session", demoSession());
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api/v1${path}`, { ...init, headers, cache: "no-store" });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    throw new RequestError(
      typeof detail === "string" ? detail : detail?.[0]?.msg ?? `The request failed (${response.status}).`,
      response.status,
    );
  }
  if (response.headers.get("Content-Type")?.includes("text/csv")) return await response.text() as T;
  return await response.json() as T;
}

export function post<T>(path: string, role: Role, body: unknown = {}) {
  return request<T>(path, role, { method: "POST", body: JSON.stringify(body) });
}

export function text(value: unknown, fallback = "—"): string {
  if (typeof value === "string" || typeof value === "number") return String(value);
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (value == null) return fallback;
  return JSON.stringify(value);
}

export const canWrite = (role: Role) => role === "admin" || role === "compliance";
