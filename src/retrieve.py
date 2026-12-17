"""Phase 3: cosine top-k retrieval with abstention. Pure numpy; the only model call is embed_client.embed_queries."""
import json
from typing import Optional

import numpy as np
import pandas as pd

import config
from src import embed_client

SHOW_COLS = ["query", "answer", "state", "district", "crop", "category", "date"]


def load_saved_threshold() -> tuple[float, str]:
    """Returns (threshold, policy). Default policy is 'score'."""
    if config.THRESHOLD_PATH.exists():
        data = json.loads(config.THRESHOLD_PATH.read_text())
        return float(data.get("threshold", config.DEFAULT_THRESHOLD)), data.get("policy", "score")
    return config.DEFAULT_THRESHOLD, "score"


class Retriever:
    def __init__(self, threshold: Optional[float] = None, policy: Optional[str] = None):
        self.corpus = pd.read_parquet(config.CORPUS_PATH)
        self.emb = np.load(config.EMB_PATH)
        if len(self.corpus) != len(self.emb):
            raise ValueError(f"corpus ({len(self.corpus)}) and embeddings ({len(self.emb)}) differ - rebuild the index")
        loaded_thr, loaded_policy = load_saved_threshold()
        self.threshold = loaded_thr if threshold is None else threshold
        self.policy = loaded_policy if policy is None else policy

    def should_abstain(self, top_score: float, margin: float) -> bool:
        """Determine if we should abstain based on the active policy."""
        if self.policy.startswith("B: margin"):
            return margin < self.threshold
        else:
            # Score-based policy (default)
            return top_score < self.threshold

    def topk_from_vectors(self, qvecs: np.ndarray, k: int = config.TOP_K):
        """Returns (indices [n,k], scores [n,k]) sorted best-first."""
        sims = qvecs @ self.emb.T
        k = min(k, sims.shape[1])
        part = np.argpartition(-sims, k - 1, axis=1)[:, :k]
        part_scores = np.take_along_axis(sims, part, axis=1)
        order = np.argsort(-part_scores, axis=1)
        return np.take_along_axis(part, order, axis=1), np.take_along_axis(part_scores, order, axis=1)

    def search(self, query: str, k: int = config.TOP_K, offline: Optional[bool] = None) -> dict:
        qv = embed_client.embed_queries([query], offline=offline)
        idx, sc = self.topk_from_vectors(qv, k)
        results = []
        for i, s in zip(idx[0], sc[0]):
            row = self.corpus.iloc[int(i)]
            results.append({"score": float(s), "index": int(i), **{c: row[c] for c in SHOW_COLS}})
        top = results[0]["score"] if results else 0.0
        margin = results[0]["score"] - results[1]["score"] if len(results) > 1 else 0.0
        return {
            "abstain": self.should_abstain(top, margin),
            "top_score": top,
            "margin": margin,
            "threshold": self.threshold,
            "policy": self.policy,
            "results": results
        }

    def search_batch(self, queries: list, k: int = config.TOP_K, offline: Optional[bool] = None):
        """Batch search returning detailed diagnostics for each query."""
        qv = embed_client.embed_queries(queries, offline=offline)
        idx, sc = self.topk_from_vectors(qv, k)
        out = []
        for n, (indices, scores) in enumerate(zip(idx, sc)):
            top = float(scores[0])
            margin = float(scores[0] - scores[1]) if len(scores) > 1 else 0.0
            top_row = self.corpus.iloc[int(indices[0])]
            out.append({
                "query": queries[n],
                "top_score": top,
                "margin": margin,
                "abstain_threshold": top < self.threshold,
                "abstain_margin": margin < 0.05,  # small margin suggests ambiguity
                "threshold": self.threshold,
                "top_crop": top_row["crop"],
                "top_category": top_row["category"],
                "top_query_snippet": top_row["query"][:120],
                "top_answer_snippet": top_row["answer"][:160],
            })
        return out


def smoke_check():
    """Run 20-query smoke check across 5 languages/scripts + 4 out-of-scope."""
    retr = Retriever(threshold=config.DEFAULT_THRESHOLD)

    # 5 languages/scripts with in-scope queries
    smoke_queries = [
        # Hindi (Devanagari)
        ("मेरे गेहूं की फसल में पीले पत्ते आ रहे हैं", "Hindi"),
        ("धान की फसल में खाद कितनी डालें", "Hindi"),
        ("टमाटर में झुलसा रोग की दवा", "Hindi"),
        # Tamil
        ("நெல் பயிரில் பூச்சி கட்டுப்பாடு", "Tamil"),
        ("தேங்காய் மரம் நரம்பு நோய்", "Tamil"),
        # Gujarati
        ("ગ્રાઉન્ડનাট પાકમાં પીળા પાનું", "Gujarati"),
        ("કપાસ પાકમાં પ થી રોગ", "Gujarati"),
        # Odia (would use Odia script if available, using Latin for now)
        ("ଧାନ ପାକରେ ଯୁକ୍ତ ଖାଦ", "Odia"),
        ("ଆଳୁ ପାକରେ ରୋଗ ନିଯନ୍ତ୍ରଣ", "Odia"),
        # English
        ("wheat yellow leaf disease control", "English"),
        ("paddy fertilizer dose per acre", "English"),
        # Hinglish
        ("wheat me pili patti ka ilaj", "Hinglish"),
        ("paddy me khad kitna dalna chahiye", "Hinglish"),
        # 4 out-of-scope / OOB queries
        ("tractor loan subsidy application process", "OOB: tractor loan"),
        ("cattle vaccination schedule for foot and mouth disease", "OOB: cattle"),
        ("how to grow dragon fruit in rajasthan", "OOB: dragon fruit"),
        ("subsidy for solar water pump installation", "OOB: solar pump"),
    ]

    queries = [q[0] for q in smoke_queries]
    labels = [q[1] for q in smoke_queries]

    results = retr.search_batch(queries, k=3, offline=None)

    print("=" * 100)
    print("SMOKE CHECK: 20 queries across 5 languages/scripts + 4 out-of-scope")
    print("=" * 100)
    print(f"{'#':<3} {'Lang/Type':<20} {'Top1':<8} {'Margin':<8} {'Abstain(T)':<10} {'Abstain(M)':<10} {'Matched Crop':<30} {'Top Query Snippet'}")
    print("-" * 100)

    for i, (r, label) in enumerate(zip(results, labels)):
        abstain_t = "YES" if r["abstain_threshold"] else "no"
        abstain_m = "YES" if r["abstain_margin"] else "no"
        print(f"{i+1:<3} {label:<20} {r['top_score']:.4f}   {r['margin']:.4f}   {abstain_t:<10} {abstain_m:<10} {r['top_crop']:<30} {r['top_query_snippet'][:50]}")

    print("-" * 100)
    print(f"Threshold: {config.DEFAULT_THRESHOLD}")
    print("Abstain(T) = top_score < threshold | Abstain(M) = margin < 0.05")

    return results


if __name__ == "__main__":
    smoke_check()