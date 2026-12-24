const API_BASE = (import.meta.env.VITE_API_BASE ?? "").replace(/\/$/, "");

export interface AdvisePayload {
  query: string;
  lang_hint?: string;
  lat?: number;
  lon?: number;
}

export interface AdviseResponse {
  status: "verified" | "kcc" | "abstain";
  lang: string;
  answer: string;
  cos: number;
  ticket_id?: number;
  crop?: string;
  state?: string;
  pivot?: string;
  reasons?: string;
  cautions?: string[];
  weather?: string | null;
  active_floor?: number;
}

export interface EscalationTicket {
  id: number;
  created_at: number;
  farmer_chat_id: number;
  lang: string;
  query: string;
  reason: string;
  cos: number;
  status: "open" | "resolved" | "revoked";
  answer: string | null;
}

export interface MemoryStats {
  open: number;
  resolved: number;
  revoked: number;
  indexed: number;
  en_pivots: number;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    ...init,
  });
  if (!res.ok) {
    throw new Error(`${res.status} ${await res.text()}`);
  }
  return res.json() as Promise<T>;
}

export const postAdvise = (body: AdvisePayload) =>
  req<AdviseResponse>("/v2/advise", { method: "POST", body: JSON.stringify(body) });

export const fetchTickets = async (limit = 20): Promise<EscalationTicket[]> =>
  (await req<{ tickets: EscalationTicket[] }>(`/v2/tickets?limit=${limit}`)).tickets;

export const replyTicket = (ticketId: number, answer: string) =>
  req<{ resolved: number; pivot: string }>(`/v2/tickets/${ticketId}/reply`, {
    method: "POST",
    body: JSON.stringify({ answer }),
  });

export const revokeVerified = (ticketId: number) =>
  req<{ revoked: number }>(`/v2/verified/${ticketId}`, { method: "DELETE" });

export const fetchStats = () => req<MemoryStats>("/v2/stats");
