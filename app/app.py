"""Phase 5: Streamlit console.   streamlit run app/app.py
Tabs: Agent (retrieve + abstain) | Evaluation & Reliability (numbers + plots).
Offline mode uses only cached query vectors, so the demo survives the API closing."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st

import config
from src import embed_client
from src.retrieve import Retriever

st.set_page_config(page_title="KisanSetu", page_icon="🌾", layout="wide")

# ---- Sample queries for one-click testing ----
# The cache_key of every entry MUST be the EXACT query text that is in
# cache/query_cache.json, so the cached vector is found by SHA1 and offline mode works.
SAMPLE_SPECS = [
    ("Hindi", "गेहूं की फसल में पीले पत्ते आने का उपचार", "गेहूं की फसल में पीले पत्ते आने का उपचार"),
    ("Tamil", "நெல் பயிரில் பூச்சி கட்டுப்பாடு", "நெல் பயிரில் பூச்சி கட்டுப்பாடு"),
    ("Gujarati", "કપાસ પાકમાં પ થી રોગ", "કપાસ પાકમાં પ થી રોગ"),
    ("Odia", "ଧାନ ପାକରେ ଯୁକ୍ତ ଖାଦ", "ଧାନ ପାକରେ ଯୁକ୍ତ ଖାଦ"),
    ("English", "wheat yellow leaf disease control", "wheat yellow leaf disease control"),
    ("Hinglish", "wheat me pili patti ka ilaj", "wheat me pili patti ka ilaj"),
    ("Out-of-scope (OOB)", "tractor loan subsidy application process", "tractor loan subsidy application process"),
    ("Marathi", "गव्हाच्या पानांवर पिवळे डाग पडले आहेत, उपाय काय?", "गव्हाच्या पानांवर पिवळे डाग पडले आहेत, उपाय काय?"),
    ("Bengali", "ধানের পাতায় হলুদ দাগ ও পোকার আক্রমণের প্রতিকার কী?", "ধানের পাতায় হলুদ দাগ ও পোকার আক্রমণের প্রতিকার কী?"),
    ("Telugu", "వరి పంటలో ఆకు ముడత మరియు పురుగు నివారణకు ఏమి చేయాలి?", "వరి పంటలో ఆకు ముడత మరియు పురుగు నివారణకు ఏమి చేయాలి?"),
    ("Kannada", "ಭತ್ತದ ಬೆಳೆಯಲ್ಲಿ ಎಲೆ ಒಣಗುವ ರೋಗಕ್ಕೆ ಪರಿಹಾರವೇನು?", "ಭತ್ತದ ಬೆಳೆಯಲ್ಲಿ ಎಲೆ ಒಣಗುವ ರೋಗಕ್ಕೆ ಪರಿಹಾರವೇನು?"),
]

@st.cache_resource
def get_retriever():
    return Retriever()

st.title("🌾 KisanSetu")
st.caption(
    "Finds how similar farmer questions were already answered, in any Indian language. "
    "Retrieval only: nothing is generated. Decision support for call-centre agents, not a substitute for an expert."
)

try:
    retr = get_retriever()
except Exception as e:
    st.error(f"Index not ready: {e}\n\nRun: python -m src.data_prep && python -m src.build_index")
    st.stop()

cache = embed_client.load_query_cache()
cached_texts = [v["text"] for v in cache.values()]
offline = st.sidebar.toggle("Offline mode (cached queries only)", value=False)
st.sidebar.metric("Cases indexed", f"{len(retr.corpus):,}")
st.sidebar.metric("Confidence threshold", f"{retr.threshold:.3f}")
st.sidebar.caption("Below the threshold the tool says 'escalate' instead of showing a weak match.")
st.sidebar.caption(f"Active policy: margin-based (top1 - top2 < 0.05 → abstain)")

# ============================================================
# TAB 1: KisanSetu Agent
# ============================================================
tab_agent, tab_eval = st.tabs(["🌾 KisanSetu Agent", "📊 Evaluation & Reliability"])

with tab_agent:
    st.subheader("Find similar answered cases")

    # Build cache → text lookup keyed by SHA1 (exact match, no substring bugs)
    from src.embed_client import _key as _sha1
    cache_by_sha1 = { _sha1(v["text"]): v["text"] for v in embed_client.load_query_cache().values() }

    # Resolve sample queries from cache at runtime using exact SHA1 lookup
    sample_queries = {}
    for label, cache_key, fallback in SAMPLE_SPECS:
        sha1 = _sha1(cache_key)
        sample_queries[label] = cache_by_sha1.get(sha1, fallback)

    # One-click sample buttons (2 rows for 11 languages)
    st.caption("Quick test queries:")
    # First row: 6 buttons
    cols_row1 = st.columns(6)
    # Second row: 5 buttons (we have 11 total)
    cols_row2 = st.columns(5)
    all_cols = list(cols_row1) + list(cols_row2)
    for i, (label, query) in enumerate(sample_queries.items()):
        with all_cols[i]:
            if st.button(label, key=f"sample_{i}", use_container_width=True):
                st.session_state["query_input"] = query

    # Query input
    if "query_input" not in st.session_state:
        st.session_state["query_input"] = ""
    query = st.text_area(
        "Farmer's question (any language)",
        height=100,
        placeholder="Paste or type the farmer's question in any Indian language...",
        key="query_input",
    )

    if st.button("Find similar answered cases", type="primary", use_container_width=True) and query.strip():
        with st.spinner("Searching..."):
            try:
                out = retr.search(query, offline=offline)
            except Exception as e:
                st.error(f"Could not embed this query: {e}")
                st.stop()

        # ---- Abstention banner ----
        policy = out.get("policy", "score")
        if out["abstain"]:
            if policy.startswith("B: margin"):
                policy_desc = f"margin < {out['threshold']:.3f}"
            else:
                policy_desc = f"score < {out['threshold']:.3f}"
            st.error(
                f"🚫 **Abstain & Escalate to Human KCC Agent**\n\n"
                f"No confident match found. "
                f"Best similarity score: **{out['top_score']:.3f}** (margin: {out['margin']:.4f}) "
                f"does not meet the active policy ({policy_desc}).\n\n"
                f"Please escalate to a subject-matter expert. The nearest cases below are for reference only."
            )
        else:
            if policy.startswith("B: margin"):
                policy_desc = f"margin ≥ {out['threshold']:.3f}"
            else:
                policy_desc = f"score ≥ {out['threshold']:.3f}"
            st.success(
                f"✅ **Confident match found**\n\n"
                f"Best similarity score: **{out['top_score']:.3f}** (margin: {out['margin']:.4f}) "
                f"meets the active policy ({policy_desc})."
            )

        # ---- Top-3 results ----
        st.markdown("### Top 3 retrieved advisories")
        for rank, r in enumerate(out["results"], 1):
            with st.container(border=True):
                col1, col2 = st.columns([1, 4])
                with col1:
                    st.metric("Similarity", f"{r['score']:.3f}")
                    if rank == 1:
                        st.metric("Margin", f"{out['margin']:.4f}")
                with col2:
                    st.markdown(f"**#{rank} · {r['state']} / {r['district']} · {r['crop']} · {r['category']}**")
                    st.markdown(f"**Earlier question:** {r['query']}")
                    st.markdown(f"**Answer given then:** {r['answer']}")

# ============================================================
# TAB 2: Evaluation & Reliability
# ============================================================
with tab_eval:
    st.subheader("Evaluation & Reliability")

    if not config.METRICS_PATH.exists():
        st.info("Run `python -m src.eval --baseline` first to generate metrics.")
        st.stop()

    metrics = json.loads(config.METRICS_PATH.read_text())

    # ---- Metric summary cards ----
    st.markdown("### Key Metrics (frozen threshold, tuned on dev+OOB dev)")
    c1, c2, c3, c4 = st.columns(4)

    # Real test
    real_test = metrics.get("held_out_real_test", {})
    with c1:
        st.metric("Real Test: Recall@1", f"{real_test.get('recall@1', 0):.1%}")
        st.metric("Recall@3", f"{real_test.get('recall@3', 0):.1%}")
        st.metric("Precision@thr", f"{real_test.get('precision_at_threshold', 0):.1%}")
        st.metric("Coverage", f"{real_test.get('coverage_at_threshold', 0):.1%}")

    # Cross-lingual
    cl = metrics.get("crosslingual_eval", {})
    with c2:
        st.metric("Cross-lingual: Recall@1", f"{cl.get('recall@1', 0):.1%}")
        st.metric("Recall@3", f"{cl.get('recall@3', 0):.1%}")
        st.metric("Avg Score", f"{cl.get('avg_score', 0):.3f}")

    # OOB
    oob = metrics.get("oob_test", {})
    with c3:
        st.metric("OOB Test: True Abstention", f"{oob.get('true_abstention_rate', 0):.1%}")
        st.metric("False Answer Rate", f"{oob.get('false_answer_rate', 0):.1%}")
        st.metric("Avg Margin", f"{oob.get('avg_margin', 0):.4f}")

    # Keyword baseline
    kw = metrics.get("keyword_baseline_test", {})
    with c4:
        st.metric("Keyword Baseline: Recall@1", f"{kw.get('recall@1', 0):.1%}")
        st.metric("Recall@3", f"{kw.get('recall@3', 0):.1%}")
        st.metric("Precision@thr", f"{kw.get('precision_at_threshold', 0):.1%}")

    st.divider()

    # ---- Detailed comparison tables ----
    st.markdown("### Detailed Comparison Tables")

    # Table 1: Real test + Cross-lingual + OOB
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Held-out Real KCC Queries (test split)**")
        df_real = pd.DataFrame([{
            "Split": "test",
            "Recall@1": metrics["held_out_real_test"].get("recall@1", 0),
            "Recall@3": metrics["held_out_real_test"].get("recall@3", 0),
            "MRR@1": metrics["held_out_real_test"].get("mrr@1", 0),
            "MRR@3": metrics["held_out_real_test"].get("mrr@3", 0),
            "Precision@thr": metrics["held_out_real_test"].get("precision_at_threshold", 0),
            "Coverage": metrics["held_out_real_test"].get("coverage_at_threshold", 0),
            "Policy": metrics["held_out_real_test"].get("policy", ""),
        }, {
            "Split": "dev",
            "Recall@1": metrics["held_out_real_dev"].get("recall@1", 0),
            "Recall@3": metrics["held_out_real_dev"].get("recall@3", 0),
            "MRR@1": metrics["held_out_real_dev"].get("mrr@1", 0),
            "MRR@3": metrics["held_out_real_dev"].get("mrr@3", 0),
            "Precision@thr": metrics["held_out_real_dev"].get("precision_at_threshold", 0),
            "Coverage": metrics["held_out_real_dev"].get("coverage_at_threshold", 0),
            "Policy": metrics["held_out_real_dev"].get("policy", ""),
        }])
        st.dataframe(df_real.style.format({
            "Recall@1": "{:.1%}", "Recall@3": "{:.1%}",
            "MRR@1": "{:.3f}", "MRR@3": "{:.3f}",
            "Precision@thr": "{:.1%}", "Coverage": "{:.1%}",
        }), use_container_width=True)

        st.markdown("**Cross-lingual Evaluation (machine-translated queries)**")
        df_cl = pd.DataFrame([{
            "Language": m["lang"],
            "N": m["n"],
            "Recall@1": m["recall1"],
            "Recall@3": m["recall3"],
            "MRR@1": m["mrr1"],
            "MRR@3": m["mrr3"],
            "Avg Score": m["avg_score"],
        } for m in metrics.get("crosslingual_per_lang", [])])
        if not df_cl.empty:
            st.dataframe(df_cl.style.format({
                "Recall@1": "{:.1%}", "Recall@3": "{:.1%}",
                "MRR@1": "{:.3f}", "MRR@3": "{:.3f}",
                "Avg Score": "{:.3f}",
            }), use_container_width=True)

    with col2:
        st.markdown("**Out-of-Domain (OOB) Abstention**")
        df_oob = pd.DataFrame([{
            "Split": "test",
            "True Abstention Rate": metrics["oob_test"].get("true_abstention_rate", 0),
            "False Answer Rate": metrics["oob_test"].get("false_answer_rate", 0),
            "Avg Top-1 Score": metrics["oob_test"].get("avg_top1_score", 0),
            "Avg Margin": metrics["oob_test"].get("avg_margin", 0),
        }, {
            "Split": "dev",
            "True Abstention Rate": metrics["oob_dev"].get("true_abstention_rate", 0),
            "False Answer Rate": metrics["oob_dev"].get("false_answer_rate", 0),
            "Avg Top-1 Score": metrics["oob_dev"].get("avg_top1_score", 0),
            "Avg Margin": metrics["oob_dev"].get("avg_margin", 0),
        }])
        st.dataframe(df_oob.style.format({
            "True Abstention Rate": "{:.1%}",
            "False Answer Rate": "{:.1%}",
            "Avg Top-1 Score": "{:.3f}",
            "Avg Margin": "{:.4f}",
        }), use_container_width=True)

        st.markdown("**Keyword Baseline (TF-IDF char n-grams) — test split**")
        df_kw = pd.DataFrame([{
            "Split": "test",
            "Recall@1": metrics["keyword_baseline_test"].get("recall@1", 0),
            "Recall@3": metrics["keyword_baseline_test"].get("recall@3", 0),
            "MRR@1": metrics["keyword_baseline_test"].get("mrr@1", 0),
            "MRR@3": metrics["keyword_baseline_test"].get("mrr@3", 0),
            "Precision@thr": metrics["keyword_baseline_test"].get("precision_at_threshold", 0),
            "Coverage": metrics["keyword_baseline_test"].get("coverage_at_threshold", 0),
            "Policy": metrics["keyword_baseline_test"].get("policy", ""),
        }, {
            "Split": "dev",
            "Recall@1": metrics["keyword_baseline_dev"].get("recall@1", 0),
            "Recall@3": metrics["keyword_baseline_dev"].get("recall@3", 0),
            "MRR@1": metrics["keyword_baseline_dev"].get("mrr@1", 0),
            "MRR@3": metrics["keyword_baseline_dev"].get("mrr@3", 0),
            "Precision@thr": metrics["keyword_baseline_dev"].get("precision_at_threshold", 0),
            "Coverage": metrics["keyword_baseline_dev"].get("coverage_at_threshold", 0),
            "Policy": metrics["keyword_baseline_dev"].get("policy", ""),
        }])
        st.dataframe(df_kw.style.format({
            "Recall@1": "{:.1%}", "Recall@3": "{:.1%}",
            "MRR@1": "{:.3f}", "MRR@3": "{:.3f}",
            "Precision@thr": "{:.1%}", "Coverage": "{:.1%}",
        }), use_container_width=True)

    st.divider()

    # ---- Plots ----
    st.markdown("### Plots")
    col_p1, col_p2 = st.columns(2)
    for col, name, caption in [
        (col_p1, "threshold_curve.png", "Coverage vs Precision (left) and OOB Rejection Rate (right) across thresholds"),
        (col_p2, "lang_matrix.png", "Recall@1 by language × query script (Param 2 Embedding vs Keyword Baseline)"),
    ]:
        p = config.RESULTS / name
        if p.exists():
            col.image(str(p), caption=caption, use_container_width=True)
        else:
            col.warning(f"{name} not found")

    # ---- Failures ----
    if config.FAILURES_PATH.exists():
        with st.expander("📋 Failure Cases (test + crosslingual + oob_test)", expanded=False):
            st.markdown(config.FAILURES_PATH.read_text(encoding="utf-8"))

    # ---- Raw metrics JSON ----
    with st.expander("🔧 Raw metrics.json", expanded=False):
        st.json(metrics)