export interface Hit {
  id: number; rank: number; score: number;
  query: string; answer: string;
  crop: string; category: string; state: string; district: string;
}
export interface SearchResponse {
  query: string; cleaned_query: string; provider: string;
  collection: string; search_mode: string;
  abstain: boolean; abstain_reasons: string[];
  top1_dense_cosine: number; active_floor: number;
  crop_margin: number; specificity_warning: boolean;
  hits: Hit[];
  timings_ms: { embed: number; qdrant_rrf: number; total: number };
}
export interface ArenaResponse {
  query: string;
  results: Record<string, SearchResponse | { error: string }>;
}
export interface UmapPoint {
  id: number; x: number; y: number; z: number; crop: string; query: string;
}
export interface EvalModelEntry {
  provider: string; collection: string;
  counts: { test: number; crosslingual: number; oob: number };
  test_top1_crop_acc: number; test_top3_crop_acc: number;
  crosslingual_top1_crop_acc: number; crosslingual_top3_crop_acc: number;
  mean_cosine: { test: number; crosslingual: number; oob: number };
  calibrated_gates: {
    en: { floor: number; en_accept: number; oob_reject: number; bal_acc: number };
    indic_floor_p15: number;
  };
  elapsed_s: number;
}
export interface EvalSummaryResponse { models: Record<string, EvalModelEntry>; }
export interface LoadSimResponse {
  requests: number; provider: string; qps: number;
  p50_ms: number; p95_ms: number; p99_ms: number;
  cache_hit_ratio: number; abstain_rate: number; total_ms: number;
}
export type DataMode = "live" | "demo";
interface DemoSnapshots {
  search: Record<string, Record<string, SearchResponse>>;
  arena: Record<string, ArenaResponse>;
  load_sim: Record<string, LoadSimResponse>;
}
const ENV_BASE = (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE;
const IS_LOCAL = typeof window !== "undefined" &&
  (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");
const BASE = ENV_BASE || "http://127.0.0.1:8000";
let currentMode: DataMode = ENV_BASE || IS_LOCAL ? "live" : "demo";
const modeListeners = new Set<(m: DataMode) => void>();
let snapPromise: Promise<DemoSnapshots> | null = null;

function setMode(next: DataMode) {
  if (currentMode === next) return;
  currentMode = next;
  modeListeners.forEach((fn) => fn(next));
}
export function getDataMode(): DataMode { return currentMode; }
export function subscribeDataMode(fn: (m: DataMode) => void): () => void {
  modeListeners.add(fn);
  fn(currentMode);
  return () => { modeListeners.delete(fn); };
}
function loadSnapshots(): Promise<DemoSnapshots> {
  if (!snapPromise) {
    snapPromise = fetch("/demo/snapshots.json").then((r) => {
      if (!r.ok) throw new Error("Missing /demo/snapshots.json");
      return r.json() as Promise<DemoSnapshots>;
    });
  }
  return snapPromise;
}
function pickPresetKey(query: string, keys: string[]): string {
  const q = query.trim().toLowerCase();
  const exact = keys.find((k) => k.toLowerCase() === q);
  if (exact) return exact;
  const tokens = q.split(/\s+/).filter((t) => t.length > 2);
  let best = keys[0], bestScore = -1;
  for (const k of keys) {
    const kl = k.toLowerCase();
    const score = tokens.reduce((a, t) => a + (kl.includes(t) ? 1 : 0), 0);
    if (score > bestScore) { bestScore = score; best = k; }
  }
  return best;
}
async function fetchLive<T>(path: string, init?: RequestInit): Promise<T> {
  if (currentMode === "demo") throw new Error("DEMO_MODE");
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 8000);
  try {
    const res = await fetch(`${BASE}${path}`, { ...init, signal: ctrl.signal });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    setMode("live");
    return (await res.json()) as T;
  } catch (err) { setMode("demo"); throw err; }
  finally { clearTimeout(timer); }
}
export async function runSearch(query: string, provider = "ollama_bge_m3"): Promise<SearchResponse> {
  try {
    return await fetchLive<SearchResponse>("/search", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, provider, top_k: 5 }),
    });
  } catch {
    const snap = await loadSnapshots();
    const bucket = snap.search[provider] ?? snap.search.ollama_bge_m3;
    return bucket[pickPresetKey(query, Object.keys(bucket))];
  }
}
export async function runArena(query: string): Promise<ArenaResponse> {
  try {
    return await fetchLive<ArenaResponse>("/arena", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, top_k: 5 }),
    });
  } catch {
    const snap = await loadSnapshots();
    return snap.arena[pickPresetKey(query, Object.keys(snap.arena))];
  }
}
export async function fetchUmapPoints(limit = 2236): Promise<UmapPoint[]> {
  try { return (await fetchLive<{ points: UmapPoint[] }>(`/umap?limit=${limit}`)).points ?? []; }
  catch {
    const res = await fetch("/demo/umap_3d.json");
    if (!res.ok) throw new Error("Missing /demo/umap_3d.json");
    return ((await res.json()) as UmapPoint[]).slice(0, limit);
  }
}
export async function fetchEvalSummary(): Promise<EvalSummaryResponse> {
  try { return await fetchLive<EvalSummaryResponse>("/eval/summary"); }
  catch {
    const res = await fetch("/demo/eval_summary.json");
    if (!res.ok) throw new Error("Missing /demo/eval_summary.json");
    return (await res.json()) as EvalSummaryResponse;
  }
}
export async function runLoadSim(requests: number, provider: string, useCache: boolean): Promise<LoadSimResponse> {
  try {
    return await fetchLive<LoadSimResponse>("/simulate/load", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ requests, provider, use_cache: useCache }),
    });
  } catch {
    const snap = await loadSnapshots();
    return snap.load_sim[provider] ?? snap.load_sim.ollama_bge_m3;
  }
}
export function streamSearch(
  query: string, provider: string,
  onStage: (stage: string, ms: number) => void,
  onResult: (data: SearchResponse) => void,
  onError: (msg: string) => void,
): () => void {
  let cancelled = false;
  const timers: number[] = [];
  const replayDemo = () => {
    setMode("demo");
    runSearch(query, provider).then((data) => {
      if (cancelled) return;
      const stages: [string, number][] = [
        ["clean_and_script_detect", 1.2], ["embed_vector", data.timings_ms.embed],
        ["qdrant_hybrid_rrf", data.timings_ms.qdrant_rrf], ["calibrated_cosine_gate", data.timings_ms.total],
      ];
      stages.forEach(([st, ms], i) => timers.push(window.setTimeout(() => !cancelled && onStage(st, ms), (i + 1) * 160)));
      timers.push(window.setTimeout(() => !cancelled && onResult(data), (stages.length + 1) * 160));
    }).catch((e) => !cancelled && onError(e instanceof Error ? e.message : "Demo replay failed"));
  };
  if (currentMode === "demo") { replayDemo(); return () => { cancelled = true; timers.forEach(clearTimeout); }; }
  const es = new EventSource(`${BASE}/search/stream?q=${encodeURIComponent(query)}&provider=${encodeURIComponent(provider)}`);
  es.addEventListener("stage", (ev) => { const p = JSON.parse((ev as MessageEvent).data); onStage(p.stage, p.ms); });
  es.addEventListener("result", (ev) => { onResult(JSON.parse((ev as MessageEvent).data) as SearchResponse); es.close(); });
  es.onerror = () => { es.close(); replayDemo(); };
  return () => { cancelled = true; timers.forEach(clearTimeout); es.close(); };
}
