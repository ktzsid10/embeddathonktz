"""THE ONLY FILE THAT TALKS TO A MODEL.

Every call goes to the Param 2 Embedding endpoint given in .env. Nothing else
(no LLM, no other embedding model, no re-ranker, no translation API) may be
called anywhere in this repo. tests/test_no_other_models.py enforces this.

!! The request/response shape below is configurable because the API details come
!! in the team email and were not available when this was written. Run
!!     python -m src.embed_client
!! (Gate 1) and adjust the EMBED_* variables in .env until it passes.
"""
import hashlib
import json
import os
import time
from typing import List, Optional

import numpy as np
import requests

import config


class EmbeddingAPIError(RuntimeError):
    pass


def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    v = os.getenv(name, default)
    return v if v not in ("",) else default


def _headers() -> dict:
    key = _env("EMBED_API_KEY")
    if not key:
        raise EmbeddingAPIError("EMBED_API_KEY is missing. Fill in .env (see .env.example).")
    prefix = os.getenv("EMBED_AUTH_PREFIX", "Bearer ")
    if prefix and not prefix.endswith(" "):  # python-dotenv strips trailing spaces from .env values
        prefix += " "
    return {"Content-Type": "application/json", _env("EMBED_AUTH_HEADER", "Authorization"): prefix + key}


def _parse(obj) -> List[List[float]]:
    """Accepts the common response shapes. Extend here if the real API differs."""
    if isinstance(obj, dict):
        if "data" in obj and isinstance(obj["data"], list):
            items = sorted(obj["data"], key=lambda d: d.get("index", 0)) if isinstance(obj["data"][0], dict) else obj["data"]
            return [d["embedding"] if isinstance(d, dict) else d for d in items]
        if "embeddings" in obj:
            return obj["embeddings"]
        if "embedding" in obj:
            e = obj["embedding"]
            return e if (e and isinstance(e[0], list)) else [e]
    if isinstance(obj, list):
        return obj if (obj and isinstance(obj[0], list)) else [obj]
    raise EmbeddingAPIError(f"Unrecognised response shape: {str(obj)[:300]}")


def _request_embeddings(texts: List[str]) -> np.ndarray:
    url = _env("EMBED_API_URL")
    if not url:
        raise EmbeddingAPIError("EMBED_API_URL is missing. Fill in .env (see .env.example).")
    payload = {_env("EMBED_INPUT_FIELD", "input"): texts}
    model = _env("EMBED_MODEL_NAME")
    if model:
        payload[_env("EMBED_MODEL_FIELD", "model")] = model
    extra = _env("EMBED_EXTRA_JSON")
    if extra:
        payload.update(json.loads(extra))

    last = None
    for attempt in range(6):
        try:
            r = requests.post(url, headers=_headers(), json=payload, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                wait = float(r.headers.get("Retry-After", 2 ** attempt))
                last = f"HTTP {r.status_code}"
                time.sleep(min(wait, 30))
                continue
            r.raise_for_status()
            vecs = np.asarray(_parse(r.json()), dtype=np.float32)
            if vecs.shape[0] != len(texts):
                raise EmbeddingAPIError(f"Sent {len(texts)} texts, got {vecs.shape[0]} vectors")
            return vecs
        except requests.RequestException as e:
            last = repr(e)
            time.sleep(min(2 ** attempt, 30))
    raise EmbeddingAPIError(f"Embedding API failed after retries: {last}")


def _normalise(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=1, keepdims=True)
    return (v / np.clip(n, 1e-12, None)).astype(np.float32)


def embed_texts(texts: List[str], batch_size: Optional[int] = None) -> np.ndarray:
    """Embed a list of texts in batches. Returns unit-length float32 vectors."""
    bs = batch_size or config.BATCH_SIZE
    out = []
    for i in range(0, len(texts), bs):
        out.append(_request_embeddings([t if t.strip() else " " for t in texts[i:i + bs]]))
    return _normalise(np.vstack(out)) if out else np.zeros((0, 0), dtype=np.float32)


# ---- query cache: lets the demo keep working after API access ends ----------
def _key(t: str) -> str:
    return hashlib.sha1(t.strip().encode("utf-8")).hexdigest()


def load_query_cache() -> dict:
    if config.QUERY_CACHE_PATH.exists():
        return json.loads(config.QUERY_CACHE_PATH.read_text(encoding="utf-8"))
    return {}


def embed_queries(texts: List[str], offline: Optional[bool] = None) -> np.ndarray:
    """Embed queries with an on-disk cache. offline=True (or EMBED_OFFLINE=1) never calls the API."""
    if offline is None:
        offline = os.getenv("EMBED_OFFLINE", "0") == "1"
    config.ensure_dirs()
    cache = load_query_cache()
    missing = list(dict.fromkeys(t.strip() for t in texts if _key(t) not in cache))
    if missing:
        if offline:
            raise EmbeddingAPIError("Offline mode: this query is not in the cache and the API is unavailable.")
        vecs = embed_texts(missing)
        for t, v in zip(missing, vecs):
            cache[_key(t)] = {"text": t, "vec": np.round(v, 6).tolist()}
        config.QUERY_CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return np.asarray([cache[_key(t)]["vec"] for t in texts], dtype=np.float32)


def _selftest():
    pairs = [
        ("मेरे गेहूं की फसल में पीले पत्ते आ रहे हैं", "yellow leaves are appearing in my wheat crop"),
        ("मेरे गेहूं की फसल में पीले पत्ते आ रहे हैं", "how to apply for a tractor loan"),
    ]
    flat = [t for p in pairs for t in p]
    v = embed_texts(flat)
    same = float(v[0] @ v[1])
    diff = float(v[2] @ v[3])
    print(f"vector dim: {v.shape[1]}")
    print(f"same-meaning (Hindi vs English): {same:.3f}")
    print(f"unrelated   (Hindi vs English): {diff:.3f}")
    print("GATE 1:", "PASS" if same > diff + 0.05 else "FAIL - check API settings / model behaviour")


if __name__ == "__main__":
    _selftest()
