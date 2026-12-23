import re, time
from qdrant_client import QdrantClient, models
from src.embed_router import ModelRouter
from src.clean_data import clean_text

COLLECTION = "kisansetu_v2"
GENERIC_PHRASES = ("asked for plant protection", "plant protection", "weather forecast", "general enquiry")

class HybridRetriever:
    def __init__(self, qdrant_path="./qdrant_storage", provider="ollama_qwen3", margin_threshold=0.05):
        self.client = QdrantClient(path=qdrant_path)
        self.router = ModelRouter()
        self.provider = provider
        self.margin_threshold = margin_threshold

    def search(self, query: str, top_k: int = 5):
        t0 = time.perf_counter()
        cleaned = clean_text(query)
        low = cleaned.lower()
        tokens = re.findall(r"\w+", low)
        specificity_warning = (len(tokens) < 4) or any(p in low for p in GENERIC_PHRASES)

        q_vec, emb_ms = self.router.embed_queries([cleaned], provider=self.provider)
        vec = q_vec[0].tolist()

        t_q = time.perf_counter()
        prefetch = [
            models.Prefetch(query=vec, using="dense", limit=top_k * 4),
            models.Prefetch(query=models.Document(text=cleaned, model="Qdrant/bm25"), using="bm25", limit=top_k * 4),
        ]
        res = self.client.query_points(
            collection_name=COLLECTION,
            prefetch=prefetch,
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=top_k,
            with_payload=True,
        )
        search_ms = (time.perf_counter() - t_q) * 1000.0

        hits = []
        for rank, pt in enumerate(res.points, start=1):
            p = pt.payload or {}
            hits.append({
                "id": pt.id,
                "rank": rank,
                "score": float(pt.score),
                "query": p.get("query", ""),
                "answer": p.get("answer", ""),
                "crop": p.get("crop", "Unknown"),
                "category": p.get("category", "Unknown"),
                "state": p.get("state", ""),
                "district": p.get("district", ""),
            })

        top1_crop = hits[0]["crop"] if hits else ""
        other_ranks = [h["rank"] for h in hits if h["crop"] != top1_crop]
        crop_consensus = (1.0 / hits[0]["rank"]) - (1.0 / other_ranks[0]) if (hits and other_ranks) else 1.0
        abstain = (not hits) or specificity_warning or (crop_consensus < self.margin_threshold)

        return {
            "query": query,
            "cleaned_query": cleaned,
            "provider": self.provider,
            "abstain": abstain,
            "crop_margin": round(float(crop_consensus), 4),
            "specificity_warning": specificity_warning,
            "hits": hits[:3],
            "timings_ms": {
                "embed": round(emb_ms, 1),
                "qdrant_rrf": round(search_ms, 1),
                "total": round((time.perf_counter() - t0) * 1000.0, 1),
            },
        }
