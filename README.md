# KisanSetu v2 — Cross-Lingual Agricultural Retrieval & Safety Platform

Production-ready, **verbatim-only** agricultural advisory platform over **2,236 cleaned Kisan Call Centre (KCC)** records. Built to eliminate hallucinated pesticide dosages via script-aware hybrid search, calibrated dense-cosine abstention gates, and local multi-model embedding routing (`bge-m3`, `qwen3-embedding:0.6b`, plus optional `gemini-embedding-2` multimodal hook).

## Architecture

```mermaid
flowchart LR
  UI["React + TS Mission Control (:5173)\nConsole · Arena · Waterfall · 3D Nebula · Ops"] -->|HTTP / SSE| API["FastAPI (:8000)\nCache · Load Sim · Eval API"]
  API --> Clean["Unicode NFC + HTML Unescape\nSpecificity & Script Detector"]
  Clean -->|Indic| Dense["Qdrant Dense Search"]
  Clean -->|English| RRF["Qdrant Dense + BM25 RRF"]
  Clean --> Router["ModelRouter"]
  Router --> BGE["Ollama bge-m3 (default)"]
  Router --> Qwen["Ollama qwen3-embedding:0.6b"]
  Router -.->|Optional| Gem["Gemini Embedding 2 (Multimodal)"]
  Dense & RRF --> Gate["Per-Model & Per-Script Cosine Gate\nPass Verbatim vs. Abstain & Escalate"]
```

## Benchmarks (384 Evaluation Queries)

Evaluated across `test_queries.csv` (264 EN), `crosslingual_eval.csv` (40 Indic), and `oob_queries.csv` (80 OOB):

| Provider | Collection | EN Top-1 | EN Top-3 | Indic Top-3 | EN/OOB Bal. Acc | Calibrated Floor (EN / Indic) | Eval Time |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`ollama_bge_m3` (default)** | `kisansetu_bge_m3` | 51.1% | **68.2%** | **45.0%** | **65.1%** | `0.730` / `0.528` | **53.2s** |
| **`ollama_qwen3`** | `kisansetu_v2` | **54.9%** | 67.4% | 30.0% | 63.3% | `0.630` / `0.515` | 150.0s |

* **Why script-aware routing?** Non-ASCII Indic queries bypass BM25 to avoid Devanagari stopword contamination against an English-majority KCC corpus, while English queries use Dense + BM25 RRF.
* **Burst Load Simulation (18 requests, cache enabled):** `p50 = 0.0 ms` (cached), `p95/p99 = 260.0 ms` (cold), `66.7%` cache hit ratio, `2.65 QPS`.

## Mission-Control UI Tabs

1. **Agent Console:** Cross-lingual query bar, Indic/OOB presets, active floor & abstention reason trace, verbatim advisories.
2. **Model Arena:** Side-by-side comparison of `ollama_bge_m3` and `ollama_qwen3` on their dedicated Qdrant collections.
3. **Latency Waterfall:** Live SSE pipeline stage trace (`embed`, `qdrant_rrf`, `total` ms).
4. **3D Nebula & Sim:** Interactive 3D UMAP scatter of all 2,236 advisories with a live cosine-floor slider and district/state pulse.
5. **Ops & Benchmarks:** One-click Monsoon Burst Load Simulator + frozen 384-query scorecard.

## Quickstart

```bash
# 1. Start both FastAPI (:8000) and Vite (:5173)
./scripts/dev.sh

# Or run via Docker Compose
docker compose up --build

# 2. Re-run data cleaning, indexing, evaluation, or tests
PYTHONPATH=. python -m src.clean_data
PYTHONPATH=. python -m src.hybrid_index --provider ollama_bge_m3 --collection kisansetu_bge_m3
PYTHONPATH=. python -m src.eval_v2 --provider ollama_bge_m3 --collection kisansetu_bge_m3
PYTHONPATH=. pytest tests/ -q
```