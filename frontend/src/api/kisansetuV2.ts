const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");
const ADMIN_KEY = (import.meta.env.VITE_ADMIN_API_KEY ?? "").trim();

export interface AdviseRequest {
  query: string;
  lang_hint?: string;
  lat?: number;
  lon?: number;
}

export interface AdviseResponse {
  status: "verified" | "kcc" | "abstain";
  answer: string;
  lang: string;
  cos: number;
  pivot?: string;
  crop?: string;
  state?: string;
  ticket_id?: number;
  active_floor?: number;
  cautions?: string[];
  weather?: string;
  reasons?: string;
}

export interface EscalationTicket {
  id: number;
  query: string;
  lang: string;
  reason: string;
  cos: number;
  status: string;
  answer?: string;
  created_at?: string;
}

export interface MemoryStats {
  open: number;
  resolved: number;
  revoked: number;
  indexed: number;
  en_pivots: number;
}

async function req<T>(path: string, init?: RequestInit & { admin?: boolean }): Promise<T> {
  const adminHeaders: Record<string, string> =
    init?.admin && ADMIN_KEY ? { "X-API-Key": ADMIN_KEY } : {};
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...adminHeaders, ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}: ${await res.text()}`);
  }
  return (await res.json()) as T;
}

export const postAdvise = (body: AdviseRequest) =>
  req<AdviseResponse>("/v2/advise", {
    method: "POST",
    body: JSON.stringify(body),
  });

export const fetchTickets = async (limit = 20): Promise<EscalationTicket[]> =>
  (await req<{ tickets: EscalationTicket[] }>(`/v2/tickets?limit=${limit}`, { admin: true })).tickets;

export const replyTicket = (ticketId: number, answer: string) =>
  req<{ resolved: number; pivot: string }>(`/v2/tickets/${ticketId}/reply`, {
    admin: true,
    method: "POST",
    body: JSON.stringify({ answer }),
  });

export const revokeVerified = (ticketId: number) =>
  req<{ revoked: number }>(`/v2/verified/${ticketId}`, { method: "DELETE", admin: true });

export const fetchStats = () => req<MemoryStats>("/v2/stats");
