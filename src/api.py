import json, os, threading, time
from pathlib import Path
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from qdrant_client import QdrantClient
from src.embed_router import ModelRouter
from src.retriever_v2 import HybridRetriever

app = FastAPI(title="KisanSetu v2 API", version="2.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

router = ModelRouter()
_qdrant_lock = threading.RLock()
_qdrant_client: QdrantClient | None = None
_retrievers: dict[str, HybridRetriever] = {}
_cache: dict[tuple[str, str], dict] = {}

MONSOON_QUERIES = [
    "गेहूं में पीला रतुआ रोग",
    "cotton leaf curl whitefly spray dosage",
    "paddy blast fungicide dose per acre",
    "asked for plant protection",
    "dragon fruit export subsidy",
    "tomato early blight control",
]

def get_retriever(provider: str = "ollama_bge_m3") -> HybridRetriever:
    global _qdrant_client
    with _qdrant_lock:
        if _qdrant_client is None:
            _qdrant_client = QdrantClient(path=os.getenv("QDRANT_PATH", "./qdrant_storage"))
        if provider not in _retrievers:
            _retrievers[provider] = HybridRetriever(provider=provider, client=_qdrant_client)
        return _retrievers[provider]

class SearchRequest(BaseModel):
    query: str
    provider: str = "ollama_bge_m3"
    top_k: int = 5

class LoadSimRequest(BaseModel):
    requests: int = 24
    provider: str = "ollama_bge_m3"
    use_cache: bool = True

@app.get("/health")
def health():
    return {"status": "ok", "providers": router.list_providers()}

@app.get("/providers")
def providers():
    return router.list_providers()

@app.get("/eval/summary")
def eval_summary():
    p = Path("cache/eval_summary.json")
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"models": {}}

@app.post("/search")
def search(req: SearchRequest):
    with _qdrant_lock:
        return get_retriever(req.provider).search(req.query, top_k=req.top_k)

@app.post("/arena")
def arena(req: SearchRequest):
    results = {}
    for name, avail in router.list_providers().items():
        if name.startswith("ollama_") and avail:
            try:
                with _qdrant_lock:
                    results[name] = get_retriever(name).search(req.query, top_k=req.top_k)
            except Exception as e:
                results[name] = {"error": str(e)}
    return {"query": req.query, "results": results}

@app.get("/umap")
def umap_points(limit: int = 2236):
    p = Path("cache/umap_3d.json")
    if not p.exists():
        return {"points": []}
    data = json.loads(p.read_text(encoding="utf-8"))
    return {"count": min(len(data), limit), "points": data[:limit]}

@app.get("/search/stream")
def search_stream(q: str = Query(...), provider: str = Query("ollama_bge_m3")):
    def event_gen():
        t0 = time.perf_counter()
        ret = get_retriever(provider)
        yield f"event: stage\ndata: {json.dumps({'stage': 'clean_and_gate', 'ms': round((time.perf_counter()-t0)*1000, 1)})}\n\n"
        with _qdrant_lock:
            out = ret.search(q, top_k=5)
        yield f"event: result\ndata: {json.dumps(out, ensure_ascii=False)}\n\n"
    return StreamingResponse(event_gen(), media_type="text/event-stream")

@app.post("/simulate/load")
def simulate_load(req: LoadSimRequest):
    n = max(1, min(req.requests, 100))
    latencies: list[float] = []
    abstains = cache_hits = 0
    t_start = time.perf_counter()
    ret = get_retriever(req.provider)

    for i in range(n):
        q = MONSOON_QUERIES[i % len(MONSOON_QUERIES)]
        key = (req.provider, q)
        t0 = time.perf_counter()
        if req.use_cache and key in _cache:
            out = _cache[key]
            cache_hits += 1
        else:
            with _qdrant_lock:
                out = ret.search(q, top_k=5)
            if req.use_cache:
                _cache[key] = out
        latencies.append((time.perf_counter() - t0) * 1000.0)
        if out.get("abstain"):
            abstains += 1

    total_s = max(1e-6, time.perf_counter() - t_start)
    s_lat = sorted(latencies)
    pct = lambda p: round(s_lat[min(len(s_lat) - 1, int(p * (len(s_lat) - 1)))], 2)
    return {
        "requests": n,
        "provider": req.provider,
        "qps": round(n / total_s, 2),
        "p50_ms": pct(0.50),
        "p95_ms": pct(0.95),
        "p99_ms": pct(0.99),
        "cache_hit_ratio": round(cache_hits / n, 3),
        "abstain_rate": round(abstains / n, 3),
        "total_ms": round(total_s * 1000.0, 1),
    }

@app.post("/search/multimodal")
async def search_multimodal(file: UploadFile = File(...)):
    prov = router.providers["gemini_embed_2"]
    if not prov.available:
        raise HTTPException(status_code=503, detail="Set GEMINI_API_KEY in .env to enable Gemini Embedding 2.")
    raw = await file.read()
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=prov.key)
    t0 = time.perf_counter()
    res = client.models.embed_content(
        model="gemini-embedding-2",
        contents=[types.Part.from_bytes(data=raw, mime_type=file.content_type or "image/jpeg")],
        config=types.EmbedContentConfig(output_dimensionality=768),
    )
    return {
        "filename": file.filename,
        "mime_type": file.content_type,
        "embedding_dim": len(res.embeddings[0].values),
        "embed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }

from src.advisory_router import router as advisory_router
app.include_router(advisory_router)
