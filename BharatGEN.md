# Rules for Autonomous Agent in this repo (BharatGen Embeddathon 2026)

These rules come from the competition. Breaking rule 1 means disqualification.

1. **Param 2 Embedding is the only AI model the product may use.** No LLMs, no other embedding models, no re-rankers,
   no translation APIs, no fallback model. Only `src/embed_client.py` may make a network call. Never add another.
2. Do not add any dependency that runs a model (torch, transformers, sentence-transformers, openai, anthropic, etc.).
   `pytest -q` must pass before every commit (tests/test_no_other_models.py).
3. API keys live in `.env` (git-ignored). Never hard-code or print them. Never commit `.env` or `data/raw/`.
4. Never invent API details. If the endpoint shape is unknown, ask; change `.env` or `_parse()` in embed_client.py only.
5. Work phase by phase (see README "Phases"). Do not start a phase until the previous gate has passed.
6. Never tune the threshold or any setting on the `test` split. `dev` only.
7. Keep the README "Model calls" section in sync with the code. Every call goes through `embed_client.embed_texts` / `embed_queries`.
8. The keyword baseline lives in `src/eval.py` only, behind `--baseline`. It must never be imported by the app.
9. No fabricated numbers anywhere. Every metric in the README comes from `results/metrics.json`.
10. Claude Code may be used to write code and draft eval queries at build time; say so in the README.
