from unittest.mock import patch
from fastapi.testclient import TestClient
import src.api as api

client = TestClient(api.app)

class FakeRetriever:
    def __init__(self, provider="ollama_bge_m3"):
        self.provider = provider
    def search(self, query: str, top_k: int = 5):
        abstain = "plant protection" in query.lower()
        return {
            "query": query, "cleaned_query": query, "provider": self.provider,
            "collection": "kisansetu_bge_m3", "search_mode": "hybrid_rrf",
            "abstain": abstain, "abstain_reasons": ["underspecified"] if abstain else [],
            "top1_dense_cosine": 0.78, "active_floor": 0.73, "crop_margin": 0.04,
            "specificity_warning": abstain,
            "hits": [{"id": 1, "rank": 1, "score": 0.5, "query": "wheat rust",
                      "answer": "spray propiconazole", "crop": "Wheat",
                      "category": "Cereals", "state": "Punjab", "district": "Ludhiana"}],
            "timings_ms": {"embed": 12.0, "qdrant_rrf": 3.0, "total": 15.0},
        }

def test_health_and_eval_summary():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert client.get("/eval/summary").status_code == 200

def test_search_and_arena():
    with patch("src.api.get_retriever", side_effect=lambda p="ollama_bge_m3": FakeRetriever(p)):
        r = client.post("/search", json={"query": "wheat yellow rust", "provider": "ollama_bge_m3"})
        assert r.status_code == 200 and r.json()["abstain"] is False
        ar = client.post("/arena", json={"query": "wheat yellow rust"})
        assert ar.status_code == 200
        assert "ollama_bge_m3" in ar.json()["results"] and "ollama_qwen3" in ar.json()["results"]

def test_load_sim_cache_math():
    api._cache.clear()
    with patch("src.api.get_retriever", side_effect=lambda p="ollama_bge_m3": FakeRetriever(p)):
        r = client.post("/simulate/load", json={"requests": 12, "provider": "ollama_bge_m3", "use_cache": True})
    data = r.json()
    assert r.status_code == 200
    assert data["requests"] == 12 and data["cache_hit_ratio"] == 0.5

def test_multimodal_offline_503():
    api.router.providers["gemini_embed_2"].available = False
    r = client.post("/search/multimodal", files={"file": ("leaf.jpg", b"fake", "image/jpeg")})
    assert r.status_code == 503
