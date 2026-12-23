import argparse, json, time
from pathlib import Path
import numpy as np, pandas as pd
from qdrant_client import QdrantClient, models
from src.embed_router import ModelRouter
from src.clean_data import clean_text

def _norm_crop(s): return str(s or "").strip().lower()

def eval_split(client, router, df, q_col, provider, collection, use_rrf=True, batch_size=64):
    queries = [clean_text(q) for q in df[q_col].fillna("").tolist()]
    chunks = [router.embed_queries(queries[i:i+batch_size], provider=provider)[0] for i in range(0, len(queries), batch_size)]
    vecs = np.vstack(chunks)
    rows = []
    for i, q in enumerate(queries):
        v = vecs[i].tolist()
        dense = client.query_points(collection, query=v, using="dense", limit=3, with_payload=True).points
        top1_cos = float(dense[0].score) if dense else 0.0
        is_indic = any(ord(c) > 127 for c in q)
        if use_rrf and not is_indic:
            pts = client.query_points(
                collection,
                prefetch=[
                    models.Prefetch(query=v, using="dense", limit=12),
                    models.Prefetch(query=models.Document(text=q, model="Qdrant/bm25"), using="bm25", limit=12),
                ],
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=3,
                with_payload=True,
            ).points
        else:
            pts = dense
        crops = [_norm_crop((p.payload or {}).get("crop")) for p in pts]
        gold = _norm_crop(df.iloc[i].get("crop"))
        rows.append({"cos": top1_cos, "top1_hit": bool(crops and crops[0] == gold), "top3_hit": gold in crops})
    return rows

def run_eval(provider, collection):
    t0 = time.perf_counter()
    client = QdrantClient(path="./qdrant_storage")
    router = ModelRouter()

    test_df = pd.read_csv("data/v2/test_queries.csv")
    xl_df = pd.read_csv("data/v2/crosslingual_eval.csv")
    oob_df = pd.read_csv("data/v2/oob_queries.csv")

    test_r = eval_split(client, router, test_df, "query", provider, collection, use_rrf=True)
    xl_r = eval_split(client, router, xl_df, "translated_query", provider, collection, use_rrf=False)
    oob_r = eval_split(client, router, oob_df, "query", provider, collection, use_rrf=True)

    en_cos = [r["cos"] for r in test_r]
    xl_cos = [r["cos"] for r in xl_r]
    oob_cos = [r["cos"] for r in oob_r]

    best_en = {"floor": 0.60, "bal_acc": -1.0}
    for floor in np.linspace(0.45, 0.80, 36):
        en_acc = sum(c >= floor for c in en_cos) / len(en_cos)
        oob_rej = sum(c < floor for c in oob_cos) / len(oob_cos)
        bal = 0.5 * (en_acc + oob_rej)
        if bal > best_en["bal_acc"]:
            best_en = {"floor": round(float(floor), 3), "en_accept": round(en_acc, 4), "oob_reject": round(oob_rej, 4), "bal_acc": round(bal, 4)}

    floor_indic = round(float(np.percentile(xl_cos, 15)), 3)
    entry = {
        "provider": provider,
        "collection": collection,
        "counts": {"test": len(test_r), "crosslingual": len(xl_r), "oob": len(oob_r)},
        "test_top1_crop_acc": round(sum(r["top1_hit"] for r in test_r) / len(test_r), 4),
        "test_top3_crop_acc": round(sum(r["top3_hit"] for r in test_r) / len(test_r), 4),
        "crosslingual_top1_crop_acc": round(sum(r["top1_hit"] for r in xl_r) / len(xl_r), 4),
        "crosslingual_top3_crop_acc": round(sum(r["top3_hit"] for r in xl_r) / len(xl_r), 4),
        "mean_cosine": {
            "test": round(float(np.mean(en_cos)), 4),
            "crosslingual": round(float(np.mean(xl_cos)), 4),
            "oob": round(float(np.mean(oob_cos)), 4),
        },
        "calibrated_gates": {"en": best_en, "indic_floor_p15": floor_indic},
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }

    out_path = Path("cache/eval_summary.json")
    out_path.parent.mkdir(exist_ok=True)
    bundle = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    if "models" not in bundle:
        bundle = {"models": {}}
    bundle["models"][provider] = entry
    out_path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    print(json.dumps(entry, indent=2))

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--provider", default="ollama_qwen3")
    p.add_argument("--collection", default="kisansetu_v2")
    a = p.parse_args()
    run_eval(a.provider, a.collection)

if __name__ == "__main__": main()
