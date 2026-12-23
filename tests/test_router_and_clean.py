from unittest.mock import MagicMock, patch
import numpy as np
from src.clean_data import clean_text, normalize_crop
from src.embed_router import ModelRouter, _norm

def test_clean_text():
    out = clean_text("&#2360;&#2350;&#2352;   a &amp; b")
    assert "&#" not in out and "समर" in out and out.endswith("a & b")

def test_normalize_crop():
    assert normalize_crop("POULTRY FARM") == "Poultry"
    assert normalize_crop("Goose") == "Poultry (Goose)"

def test_norm():
    v = _norm([[3.0, 4.0], [0.0, 0.0]])
    assert v.shape == (2, 2) and np.isclose(np.linalg.norm(v[0]), 1.0)

def test_gemini_missing(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert ModelRouter("http://127.0.0.1:11434").list_providers()["gemini_embed_2"] is False

def test_ollama_mocked():
    r = ModelRouter("http://127.0.0.1:11434")
    resp = MagicMock(); resp.raise_for_status.return_value = None
    resp.json.return_value = {"embeddings": [[1.0, 0.0], [0.0, 2.0]]}
    with patch("httpx.Client.post", return_value=resp):
        v, ms = r.embed_queries(["q1", "q2"])
    assert v.shape == (2, 2) and ms >= 0.0 and np.isclose(np.linalg.norm(v[1]), 1.0)
