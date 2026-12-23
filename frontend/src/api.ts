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
  abstain: boolean;
  crop_margin: number;
  specificity_warning: boolean;
  hits: Hit[];
  timings_ms: { embed: number; qdrant_rrf: number; total: number };
}

export interface ArenaResponse {
  query: string;
  results: Record<string, SearchResponse | { error: string }>;
}

const BASE = "http://127.0.0.1:8000";

export async function runSearch(query: string, provider = "ollama_qwen3"): Promise<SearchResponse> {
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

export interface UmapPoint {
  id: number;
  x: number;
  y: number;
  z: number;
  crop: string;
  query: string;
}

export async function fetchUmapPoints(limit = 2236): Promise<UmapPoint[]> {
  const res = await fetch(`${BASE}/umap?limit=${limit}`);
  if (!res.ok) throw new Error(`UMAP fetch failed: ${res.status}`);
  const data = (await res.json()) as { points: UmapPoint[] };
  return data.points ?? [];
}
