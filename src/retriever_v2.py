import re, time
from qdrant_client import QdrantClient, models
from src.embed_router import ModelRouter
from src.clean_data import clean_text

GENERIC_PHRASES = ("asked for plant protection", "plant protection", "weather forecast", "general enquiry")

PROVIDER_CONFIG = {
    "ollama_qwen3": {"collection": "kisansetu_v2", "floor_en": 0.63, "floor_indic": 0.515},
    "ollama_bge_m3": {"collection": "kisansetu_bge_m3", "floor_en": 0.73, "floor_indic": 0.528},
}

class HybridRetriever:
    def __init__(self, qdrant_path="./qdrant_storage", provider="ollama_qwen3", client=None):
        cfg = PROVIDER_CONFIG.get(provider, PROVIDER_CONFIG["ollama_qwen3"])
        self.client = client or QdrantClient(path=qdrant_path)
        self.router = ModelRouter()
        self.provider = provider
        self.collection = cfg["collection"]
        self.floor_en = cfg["floor_en"]
        self.floor_indic = cfg["floor_indic"]

    def search(self, query: str, top_k: int = 5):
        t0 = time.perf_counter()
        cleaned = clean_text(query)
        low = cleaned.lower()
        tokens = re.findall(r"\w+", low)
        specificity_warning = (len(tokens) < 4) or any(p in low for p in GENERIC_PHRASES)
        is_indic = any(ord(ch) > 127 for ch in cleaned)
        active_floor = self.floor_indic if is_indic else self.floor_en

        q_vec, emb_ms = self.router.embed_queries([cleaned], provider=self.provider)
        vec = q_vec[0].tolist()

        t_q = time.perf_counter()
        dense_res = self.client.query_points(
            collection_name=self.collection, query=vec, using="dense", limit=top_k, with_payload=True
        )
        top1_cosine = float(dense_res.points[0].score) if dense_res.points else 0.0
        top2_cosine = float(dense_res.points[1].score) if len(dense_res.points) > 1 else 0.0
        dense_margin = max(0.0, top1_cosine - top2_cosine)

        if is_indic:
            mode, res = "dense_indic", dense_res
        else:
            mode = "hybrid_rrf"
            prefetch = [
                models.Prefetch(query=vec, using="dense", limit=top_k * 4),
                models.Prefetch(query=models.Document(text=cleaned, model="Qdrant/bm25"), using="bm25", limit=top_k * 4),
            ]
            res = self.client.query_points(
                collection_name=self.collection,
                prefetch=prefetch,
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=top_k,
                with_payload=True,
            )
        search_ms = (time.perf_counter() - t_q) * 1000.0

        hits = [
            {
                "id": pt.id,
                "rank": rank,
                "score": float(pt.score),
                "query": (pt.payload or {}).get("query", ""),
                "answer": (pt.payload or {}).get("answer", ""),
                "crop": (pt.payload or {}).get("crop", "Unknown"),
                "category": (pt.payload or {}).get("category", "Unknown"),
                "state": (pt.payload or {}).get("state", ""),
                "district": (pt.payload or {}).get("district", ""),
            }
            for rank, pt in enumerate(res.points, start=1)
        ]

        reasons = []
        if not hits: reasons.append("no_hits")
        if specificity_warning: reasons.append("underspecified")
        if top1_cosine < active_floor: reasons.append("low_dense_cosine")

        return {
            "query": query,
            "cleaned_query": cleaned,
            "provider": self.provider,
            "collection": self.collection,
            "search_mode": mode,
            "abstain": bool(reasons),
            "abstain_reasons": reasons,
            "top1_dense_cosine": round(top1_cosine, 4),
            "active_floor": active_floor,
            "crop_margin": round(dense_margin, 4),
            "specificity_warning": specificity_warning,
            "hits": hits[:3],
            "timings_ms": {
                "embed": round(emb_ms, 1),
                "qdrant_rrf": round(search_ms, 1),
                "total": round((time.perf_counter() - t0) * 1000.0, 1),
            },
        }
