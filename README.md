# KisanSetu 🌾 - cross-lingual "has this been answered before?" console for farmer helplines

> BharatGen Embeddathon 2026 · Param 2 Embedding is the **only** model in this product.

**What it does.** A call-centre agent types (or pastes) a farmer's question in any Indian language. KisanSetu embeds it
with Param 2 Embedding and returns the three most similar questions already answered by experts, with the answers shown
as they were originally written. If nothing is similar enough, it **abstains** and tells the agent to escalate instead of
showing a weak match. A supervisor tab surfaces district-level weekly spikes in themes (a signal, not a prediction).

Nothing is generated: every string shown is original text from the dataset.

## Model calls (complete list)
| # | Where | What | Model |
|---|---|---|---|
| 1 | `src/build_index.py` -> `embed_client.embed_texts` | Embeds every past query once (cached to `cache/embeddings.npy`) | Param 2 Embedding |
| 2 | `src/retrieve.py` / `app/app.py` -> `embed_client.embed_queries` | Embeds the user's query (cached in `cache/query_cache.json`) | Param 2 Embedding |
| 3 | `src/eval.py` -> `embed_client.embed_queries` | Embeds evaluation queries (build time only) | Param 2 Embedding |

No LLM, no other embedding model, no re-ranker, no translation service. Similarity is plain cosine in numpy;
clustering is scikit-learn KMeans on the Param 2 vectors. `tests/test_no_other_models.py` fails if any other model
library or network client is imported outside `src/embed_client.py`.
`src/eval.py --baseline` runs a TF-IDF keyword baseline **for comparison in the evaluation only**; it is not part of the product.

AI coding tools (Claude Code) were used to write the code and draft some evaluation queries at build time.

## Data
TODO: source link of the KCC data, licence/credit, number of rows, cleaning rules (answers < 20 chars dropped,
duplicate queries removed), language/script mix found.

## Evaluation (all numbers from `results/metrics.json`)
- **Relevance proxy:** KCC has no relevance labels. A retrieved case counts as correct if its crop and category match the
  query's. This under- and over-counts in places; see failures.
- **Sets:** (a) real held-out KCC queries (never in the index, threshold tuned on the `dev` half, reported on the `test` half);
  (b) 40 hand-written messy queries (Hinglish, typos); (c) machine-translated queries, marked as such.
- TODO: paste recall@1 / recall@3, coverage and precision at the chosen threshold, keyword-baseline comparison.
- `results/threshold_curve.png` - coverage vs precision. `results/lang_matrix.png` - precision by query script x retrieved script
  (script is a proxy for language: Devanagari covers Hindi/Marathi/etc.).
- `results/failures.md` - 5 honest failures with causes.

## Limitations (be honest)
TODO: proxy labels; KCC answer quality varies; script is not language; threshold tuned on one dataset; supervisor signal
is a heuristic; the tool supports a human agent and is not advice to farmers directly.

## Run it
```bash
python -m venv .venv && source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                    # fill in the API details from the team email
python -m src.embed_client                              # Phase 0 / Gate 1
# put the KCC download in data/raw/
python -m src.data_prep                                 # Phase 1 / Gate 2
python -m src.build_index                               # Phase 2
python -m src.eval --baseline                           # Phase 4 (writes the tuned threshold)
streamlit run app/app.py                                # Phase 5
python -m src.cluster                                   # Phase 6 (optional)
pytest -q                                               # before every commit
```

## Phases
| # | Do | Gate |
|---|---|---|
| 0 | `.env`, `python -m src.embed_client` | Same-meaning Hindi/English pair scores higher than unrelated pair |
| 1 | `python -m src.data_prep` | 10,000+ usable rows (or an honest smaller subset), 20 sample rows read by a human |
| 2 | `python -m src.build_index` | `cache/embeddings.npy` exists; you know rows/sec |
| 3 | Try `Retriever().search(...)` in 20 queries across 4+ languages | Top-3 look sensible |
| 4 | Write 40 messy queries in `data/handwritten_queries.csv`, run `python -m src.eval --baseline`, write failure causes | metrics.json, 2 plots, failures.md |
| 5 | `streamlit run app/app.py`, test with `EMBED_OFFLINE=1` | App works with the network off |
| ✔ | README complete, `pytest -q` green, fresh-clone test, tag | A submittable product |
| 6 | `python -m src.cluster` (only after the checkpoint) | Clusters show readable examples |
| 7 | Feature freeze, demo recording, submit 30+ min early | Submitted |
