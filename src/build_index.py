"""Phase 2: embed every corpus query, in resumable chunks, then merge into cache/embeddings.npy.

    python -m src.build_index            # resumes automatically if interrupted
    python -m src.build_index --limit 200   # quick trial
"""
import argparse
import time

import numpy as np
import pandas as pd

import config
from src import embed_client

CHUNK_ROWS = 640


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    config.ensure_dirs()

    corpus = pd.read_parquet(config.CORPUS_PATH)
    texts = corpus["query"].tolist()
    if args.limit:
        texts = texts[: args.limit]
    n_chunks = (len(texts) + CHUNK_ROWS - 1) // CHUNK_ROWS
    t0 = time.time()
    for i in range(n_chunks):
        path = config.CHUNK_DIR / f"chunk_{i:05d}.npy"
        if path.exists():
            continue
        vecs = embed_client.embed_texts(texts[i * CHUNK_ROWS:(i + 1) * CHUNK_ROWS])
        np.save(path, vecs)
        done = min((i + 1) * CHUNK_ROWS, len(texts))
        rate = done / max(time.time() - t0, 1e-9)
        print(f"chunk {i + 1}/{n_chunks} saved ({done:,}/{len(texts):,} rows, ~{rate:.1f} rows/s this session)")

    emb = np.vstack([np.load(config.CHUNK_DIR / f"chunk_{i:05d}.npy") for i in range(n_chunks)])
    assert len(emb) == len(texts), "row count mismatch"
    np.save(config.EMB_PATH, emb)
    print(f"saved {emb.shape} -> {config.EMB_PATH}")
    if args.limit:
        print("NOTE: --limit used. Delete cache/chunks and re-run without --limit for the full index.")


if __name__ == "__main__":
    main()
