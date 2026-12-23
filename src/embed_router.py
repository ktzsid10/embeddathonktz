import argparse, os, time
import httpx, numpy as np

def _norm(v):
    a = np.asarray(v, dtype=np.float32)
    if a.ndim == 1: a = a[None, :]
    n = np.where((n := np.linalg.norm(a, axis=1, keepdims=True)) == 0.0, 1.0, n)
    return a / n

class OllamaProvider:
    def __init__(self, name, model, base_url, instr=None):
        self.name, self.model, self.base_url, self.instr = name, model, base_url, instr
        self.available = bool(base_url)

    def embed(self, texts, *, is_query=False):
        inp = [f"{self.instr}\nQuery: {t}" for t in texts] if (is_query and self.instr) else list(texts)
        t0 = time.perf_counter()
        with httpx.Client(timeout=60.0) as c:
            r = c.post(f"{self.base_url.rstrip('/')}/api/embed", json={"model": self.model, "input": inp})
            r.raise_for_status()
            vecs = _norm(r.json()["embeddings"])
        return vecs, (time.perf_counter() - t0) * 1000.0

class GeminiProvider:
    name = "gemini_embed_2"
    def __init__(self):
        self.key = os.getenv("GEMINI_API_KEY", "").strip()
        self.available = bool(self.key)

    def embed(self, texts, *, is_query=False):
        if not self.available: raise RuntimeError("GEMINI_API_KEY missing")
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=self.key)
        t0 = time.perf_counter()
        res = client.models.embed_content(
            model="gemini-embedding-2", contents=texts,
            config=types.EmbedContentConfig(output_dimensionality=768),
        )
        vecs = _norm([e.values for e in res.embeddings])
        return vecs, (time.perf_counter() - t0) * 1000.0

class ModelRouter:
    def __init__(self, ollama_base_url=None):
        url = (ollama_base_url or os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip()
        q_instr = "Instruct: Given a farmer query in any Indian language, retrieve relevant past agricultural advisories"
        self.providers = {
            "ollama_qwen3": OllamaProvider("ollama_qwen3", "qwen3-embedding:0.6b", url, q_instr),
            "ollama_bge_m3": OllamaProvider("ollama_bge_m3", "bge-m3", url),
            "gemini_embed_2": GeminiProvider(),
        }

    def list_providers(self): return {k: v.available for k, v in self.providers.items()}
    def embed_queries(self, texts, provider="ollama_qwen3"): return self.providers[provider].embed(texts, is_query=True)
    def embed_documents(self, texts, provider="ollama_qwen3"): return self.providers[provider].embed(texts, is_query=False)

def main():
    p = argparse.ArgumentParser(); p.add_argument("--smoke", action="store_true")
    if not p.parse_args().smoke: return
    r = ModelRouter()
    print("Providers:", r.list_providers())
    pair = ["fertilizer dose for wheat crop", "गेहूं की फसल में खाद की मात्रा"]
    for name, prov in r.providers.items():
        if not prov.available: continue
        try:
            v, ms = prov.embed(pair, is_query=True)
            print(f"[OK] {name}: shape={v.shape} sim={float(v[0] @ v[1]):.4f} {ms:.1f}ms")
        except Exception as e:
            print(f"[ERR] {name}: {e}")

if __name__ == "__main__": main()
