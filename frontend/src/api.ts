export interface Hit {
  id: number;
  rank: number;
  score: number;
  query: string;
  answer: string;
  crop: string;
  category: string;
  state: string;
  district: string;
}

export interface SearchResponse {
  query: string;
  cleaned_query: string;
  provider: string;
  collection: string;
  search_mode: string;
  abstain: boolean;
  abstain_reasons: string[];
  top1_dense_cosine: number;
  active_floor: number;
  crop_margin: number;
  specificity_warning: boolean;
  hits: Hit[];
  timings_ms: { embed: number; qdrant_rrf: number; total: number };
}

export interface ArenaResponse {
  query: string;
  results: Record<string, SearchResponse | { error: string }>;
}

export interface UmapPoint {
  id: number;
  x: number;
  y: number;
  z: number;
  crop: string;
  query: string;
}

export interface EvalModelEntry {
  provider: string;
  collection: string;
  counts: { test: number; crosslingual: number; oob: number };
  test_top1_crop_acc: number;
  test_top3_crop_acc: number;
  crosslingual_top1_crop_acc: number;
  crosslingual_top3_crop_acc: number;
  mean_cosine: { test: number; crosslingual: number; oob: number };
  calibrated_gates: {
    en: { floor: number; en_accept: number; oob_reject: number; bal_acc: number };
    indic_floor_p15: number;
  };
  elapsed_s: number;
}

export interface EvalSummaryResponse {
  models: Record<string, EvalModelEntry>;
}

export interface LoadSimResponse {
  requests: number;
  provider: string;
  qps: number;
  p50_ms: number;
  p95_ms: number;
  p99_ms: number;
  cache_hit_ratio: number;
  abstain_rate: number;
  total_ms: number;
}

const BASE = "http://127.0.0.1:8000";

export async function runSearch(query: string, provider = "ollama_bge_m3"): Promise<SearchResponse> {
  const res = await fetch(`${BASE}/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, provider, top_k: 5 }),
  });
  if (!res.ok) throw new Error(`Search failed: ${res.status}`);
  return res.json();
}

export async function runArena(query: string): Promise<ArenaResponse> {
  const res = await fetch(`${BASE}/arena`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, top_k: 5 }),
  });
  if (!res.ok) throw new Error(`Arena failed: ${res.status}`);
  return res.json();
}

export async function fetchUmapPoints(limit = 2236): Promise<UmapPoint[]> {
  const res = await fetch(`${BASE}/umap?limit=${limit}`);
  if (!res.ok) throw new Error(`UMAP fetch failed: ${res.status}`);
  const data = (await res.json()) as { points: UmapPoint[] };
  return data.points ?? [];
}

export async function fetchEvalSummary(): Promise<EvalSummaryResponse> {
  const res = await fetch(`${BASE}/eval/summary`);
  if (!res.ok) throw new Error(`Eval summary failed: ${res.status}`);
  return res.json();
}

export async function runLoadSim(requests: number, provider: string, useCache: boolean): Promise<LoadSimResponse> {
  const res = await fetch(`${BASE}/simulate/load`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ requests, provider, use_cache: useCache }),
  });
  if (!res.ok) throw new Error(`Load sim failed: ${res.status}`);
  return res.json();
}

export function streamSearch(
  query: string,
  provider: string,
  onStage: (stage: string, ms: number) => void,
  onResult: (data: SearchResponse) => void,
  onError: (msg: string) => void,
): () => void {
  const url = `${BASE}/search/stream?q=${encodeURIComponent(query)}&provider=${encodeURIComponent(provider)}`;
  const es = new EventSource(url);
  es.addEventListener("stage", (ev) => {
    const payload = JSON.parse((ev as MessageEvent).data);
    onStage(payload.stage, payload.ms);
  });
  es.addEventListener("result", (ev) => {
    const payload = JSON.parse((ev as MessageEvent).data) as SearchResponse;
    onResult(payload);
    es.close();
  });
  es.onerror = () => {
    onError("SSE stream disconnected (confirm FastAPI is running on :8000)");
    es.close();
  };
  return () => es.close();
}
