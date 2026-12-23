import json, time
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from src.embed_router import ModelRouter
from src.retriever_v2 import HybridRetriever

app = FastAPI(title="KisanSetu v2 API", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

router = ModelRouter()
_retrievers: dict[str, HybridRetriever] = {}

def get_retriever(provider: str = "ollama_qwen3") -> HybridRetriever:
    if provider not in _retrievers:
        _retrievers[provider] = HybridRetriever(provider=provider)
    return _retrievers[provider]

class SearchRequest(BaseModel):
    query: str
    provider: str = "ollama_qwen3"
    top_k: int = 5

@app.get("/health")
def health():
    return {"status": "ok", "providers": router.list_providers()}

@app.get("/providers")
def providers():
    return router.list_providers()

@app.post("/search")
def search(req: SearchRequest):
    return get_retriever(req.provider).search(req.query, top_k=req.top_k)

@app.post("/arena")
def arena(req: SearchRequest):
    results = {}
    for name, avail in router.list_providers().items():
        if name.startswith("ollama_") and avail:
            try:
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
def search_stream(q: str = Query(...), provider: str = Query("ollama_qwen3")):
    def event_gen():
        t0 = time.perf_counter()
        ret = get_retriever(provider)
        yield f"event: stage\ndata: {json.dumps({'stage': 'clean_and_gate', 'ms': round((time.perf_counter()-t0)*1000, 1)})}\n\n"
        out = ret.search(q, top_k=5)
        yield f"event: result\ndata: {json.dumps(out, ensure_ascii=False)}\n\n"
    return StreamingResponse(event_gen(), media_type="text/event-stream")

import threading
from fastapi import File, HTTPException, UploadFile

_cache: dict[tuple[str, str], dict] = {}
_qdrant_lock = threading.Lock()

MONSOON_QUERIES = [
    "गेहूं में पीला रतुआ रोग",
    "cotton leaf curl whitefly spray dosage",
    "paddy blast fungicide dose per acre",
    "asked for plant protection",
    "dragon fruit export subsidy",
    "tomato early blight control",
]

class LoadSimRequest(BaseModel):
    requests: int = 24
    provider: str = "ollama_qwen3"
    use_cache: bool = True

@app.post("/simulate/load")
def simulate_load(req: LoadSimRequest):
    n = max(1, min(req.requests, 100))
    latencies: list[float] = []
    abstains = 0
    cache_hits = 0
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
        raise HTTPException(
            status_code=503,
            detail="Set GEMINI_API_KEY in .env to enable Gemini Embedding 2 image/audio queries.",
        )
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
    ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return {
        "filename": file.filename,
        "mime_type": file.content_type,
        "embedding_dim": len(res.embeddings[0].values),
        "embed_ms": ms,
        "note": "Build a 768-dim Gemini Qdrant collection to retrieve directly in this vector space.",
    }
