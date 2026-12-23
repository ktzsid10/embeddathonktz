import argparse, json
from pathlib import Path
import numpy as np, pandas as pd
from qdrant_client import QdrantClient, models
from src.embed_router import ModelRouter

COLLECTION = "kisansetu_v2"

def _text_col(df):
    for c in ("query", "question", "text"):
        if c in df.columns: return c
    raise KeyError("No query/question/text column found")

def build(provider="ollama_qwen3", qdrant_path="./qdrant_storage", batch_size=64):
    df = pd.read_parquet("data/v2/corpus_clean.parquet")
    q_col = _text_col(df)
    ans_col = "answer" if "answer" in df.columns else "response"
    router = ModelRouter()

    dense_vecs = []
    for i in range(0, len(df), batch_size):
        chunk = df[q_col].iloc[i:i+batch_size].fillna("").tolist()
        vecs, _ = router.embed_documents(chunk, provider=provider)
        dense_vecs.append(vecs)
    mat = np.vstack(dense_vecs).astype(np.float32)

    client = QdrantClient(path=qdrant_path)
    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)
    client.create_collection(
        collection_name=COLLECTION,
        vectors_config={"dense": models.VectorParams(size=mat.shape[1], distance=models.Distance.COSINE)},
        sparse_vectors_config={"bm25": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )

    points = []
    for idx, row in df.iterrows():
        q_txt = str(row.get(q_col, ""))
        payload = {
            "row_id": int(idx),
            "query": q_txt,
            "answer": str(row.get(ans_col, "")),
            "crop": str(row.get("crop", "Unknown")),
            "category": str(row.get("category", "Unknown")),
            "state": str(row.get("state_name", row.get("state", ""))),
            "district": str(row.get("district_name", row.get("district", ""))),
        }
        points.append(models.PointStruct(
            id=int(idx),
            vector={
                "dense": mat[idx].tolist(),
                "bm25": models.Document(text=q_txt, model="Qdrant/bm25"),
            },
            payload=payload,
        ))
        if len(points) >= 256:
            client.upsert(COLLECTION, points=points)
            points = []
    if points:
        client.upsert(COLLECTION, points=points)

    # Precompute 3D UMAP coordinates for Step 5 nebula
    Path("cache").mkdir(exist_ok=True)
    try:
        import umap
        coords = umap.UMAP(n_components=3, metric="cosine", random_state=42).fit_transform(mat)
    except Exception:
        rng = np.random.default_rng(42)
        coords = rng.normal(size=(len(df), 3))
    umap_rows = [
        {
            "id": int(i),
            "x": float(coords[i, 0]),
            "y": float(coords[i, 1]),
            "z": float(coords[i, 2]),
            "crop": str(df.iloc[i].get("crop", "Unknown")),
            "query": str(df.iloc[i].get(q_col, ""))[:120],
        }
        for i in range(len(df))
    ]
    Path("cache/umap_3d.json").write_text(json.dumps(umap_rows), encoding="utf-8")
    print(f"Indexed {len(df)} rows into {COLLECTION} (dim={mat.shape[1]}) + cache/umap_3d.json")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--provider", default="ollama_qwen3")
    p.add_argument("--qdrant-path", default="./qdrant_storage")
    a = p.parse_args()
    build(provider=a.provider, qdrant_path=a.qdrant_path)

if __name__ == "__main__": main()
