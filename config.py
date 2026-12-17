"""Central settings. Paths, defaults and column-name candidates live here."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

DATA = ROOT / "data"
DATA_RAW = DATA / "raw"
CACHE = ROOT / "cache"
CHUNK_DIR = CACHE / "chunks"
RESULTS = ROOT / "results"

CORPUS_PATH = DATA / "corpus.parquet"
TEST_PATH = DATA / "test_queries.csv"
HANDWRITTEN_PATH = DATA / "handwritten_queries.csv"
EMB_PATH = CACHE / "embeddings.npy"
QUERY_CACHE_PATH = CACHE / "query_cache.json"
METRICS_PATH = RESULTS / "metrics.json"
THRESHOLD_PATH = RESULTS / "threshold.json"
SIGNALS_PATH = RESULTS / "signals.parquet"
CLUSTERS_PATH = RESULTS / "clusters.json"
FAILURES_PATH = RESULTS / "failures.md"

TOP_K = 3
DEFAULT_THRESHOLD = float(os.getenv("SIM_THRESHOLD", "0.55"))  # placeholder: eval.py tunes and saves the real one
BATCH_SIZE = int(os.getenv("EMBED_BATCH_SIZE", "32"))
SUBSET_ROWS = int(os.getenv("SUBSET_ROWS", "5000"))
MIN_ANSWER_CHARS = 20
MIN_QUERY_CHARS = 8
TEST_FRACTION = 0.10
RANDOM_SEED = 42
N_CLUSTERS = 30

# Normalised (lowercase, letters+digits only) column-name candidates for the KCC export.
# These are my best recollection of the public KCC schema, NOT verified. data_prep.py prints what it detects.
COLUMN_CANDIDATES = {
    "query": ["querytext", "query", "question", "farmerquery", "queries"],
    "answer": ["kccans", "answer", "kccanswer", "response", "ans"],
    "state": ["statename", "state"],
    "district": ["districtname", "district"],
    "crop": ["crop", "cropname"],
    "category": ["category", "querytype", "sector"],
    "date": ["createdon", "date", "createdat"],
}


def ensure_dirs():
    for p in (DATA_RAW, CACHE, CHUNK_DIR, RESULTS):
        p.mkdir(parents=True, exist_ok=True)
