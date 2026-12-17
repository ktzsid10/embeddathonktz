"""Phase 1: load the raw KCC export, clean it, split it, write corpus + held-out test queries.

    python -m src.data_prep                      # uses files in data/raw/
    python -m src.data_prep --input path.csv --rows 5000
"""
import argparse
import re
import sys

import numpy as np
import pandas as pd

import config
from src.textutils import clean_text, norm_key, script_of


def _norm_col(c: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(c).lower())


def _load_raw(path):
    files = [path] if path else sorted(config.DATA_RAW.glob("*.csv")) + sorted(config.DATA_RAW.glob("*.parquet"))
    if not files:
        sys.exit(f"No input found. Put the KCC download in {config.DATA_RAW} or pass --input.")
    frames = []
    for f in files:
        f = str(f)
        frames.append(pd.read_parquet(f) if f.endswith(".parquet") else pd.read_csv(f, low_memory=False, encoding_errors="replace"))
        print(f"loaded {f}: {len(frames[-1]):,} rows")
    return pd.concat(frames, ignore_index=True)


def _map_columns(df: pd.DataFrame) -> dict:
    normed = {_norm_col(c): c for c in df.columns}
    mapping = {}
    for field, cands in config.COLUMN_CANDIDATES.items():
        for c in cands:
            if c in normed:
                mapping[field] = normed[c]
                break
    print("\nDetected column mapping (check this!):")
    for field in config.COLUMN_CANDIDATES:
        print(f"  {field:9s} <- {mapping.get(field, '-- NOT FOUND --')}")
    print("All columns in file:", list(df.columns))
    missing = [f for f in ("query", "answer") if f not in mapping]
    if missing:
        sys.exit(f"\nCould not find required column(s) {missing}. Edit COLUMN_CANDIDATES in config.py.")
    return mapping


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=None)
    ap.add_argument("--rows", type=int, default=config.SUBSET_ROWS, help="subset size; 0 = all rows")
    args = ap.parse_args()
    config.ensure_dirs()

    raw = _load_raw(args.input)
    m = _map_columns(raw)

    df = pd.DataFrame({f: raw[m[f]] if f in m else "" for f in config.COLUMN_CANDIDATES})
    for c in df.columns:
        df[c] = df[c].map(clean_text)

    n0 = len(df)
    df = df[(df["query"].str.len() >= config.MIN_QUERY_CHARS) & (df["answer"].str.len() >= config.MIN_ANSWER_CHARS)]
    df = df[df["query"].map(norm_key) != df["answer"].map(norm_key)]
    # dedupe on normalised query so the same question can't sit in both corpus and test set
    df = df.assign(_k=df["query"].map(norm_key)).drop_duplicates("_k").drop(columns="_k")
    print(f"\nrows: {n0:,} -> {len(df):,} after cleaning/dedupe")

    d = pd.to_datetime(df["date"], errors="coerce", dayfirst=True)
    df["date"] = d.dt.strftime("%Y-%m-%d").fillna("")

    if args.rows and len(df) > args.rows:
        df = df.sample(args.rows, random_state=config.RANDOM_SEED)
    df = df.reset_index(drop=True)

    rng = np.random.RandomState(config.RANDOM_SEED)
    is_test = rng.rand(len(df)) < config.TEST_FRACTION
    test = df[is_test].copy()
    test["split"] = np.where(rng.rand(len(test)) < 0.5, "dev", "test")
    corpus = df[~is_test].reset_index(drop=True)

    corpus.to_parquet(config.CORPUS_PATH, index=False)
    test.to_csv(config.TEST_PATH, index=False, encoding="utf-8")

    print(f"corpus: {len(corpus):,} rows -> {config.CORPUS_PATH}")
    print(f"held-out test queries: {len(test):,} (dev {int((test.split=='dev').sum())}, test {int((test.split=='test').sum())}) -> {config.TEST_PATH}")
    print("\nQuery script mix in corpus (GATE 2 - note whether it is multilingual):")
    print(corpus["query"].map(script_of).value_counts().to_string())
    print("\nAnswer script mix:")
    print(corpus["answer"].map(script_of).value_counts().to_string())
    print("\n--- 20 random rows: READ THESE before moving on ---")
    for _, r in corpus.sample(min(20, len(corpus)), random_state=1).iterrows():
        print(f"Q: {r['query'][:120]}\nA: {r['answer'][:160]}\n   [{r['state']} | {r['crop']} | {r['category']}]\n")


if __name__ == "__main__":
    main()
