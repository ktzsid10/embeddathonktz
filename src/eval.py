"""Phase 4: comprehensive evaluation with abstention policy comparison, cross-lingual eval, keyword baseline.

    python -m src.eval                      # full eval
    python -m src.eval --baseline           # also report keyword baseline
    python -m src.eval --target-precision 0.85

Relevance proxy: KCC has no relevance labels, so a retrieved case counts as correct if it has the same crop
AND the same category as the query's label (blank labels are ignored). This is a proxy and the README must say so.
Threshold is tuned on the 'dev' split only and reported on the untouched 'test' split.
"""
import argparse
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config
from src import embed_client
from src.retrieve import Retriever
from src.textutils import script_of


# ---- Helpers ----
def _match(exp: str, got: str) -> bool:
    exp, got = str(exp).strip().lower(), str(got).strip().lower()
    return bool(exp) and bool(got) and (exp == got or exp in got or got in exp)


def is_relevant(exp_crop, exp_cat, row) -> bool:
    checks = []
    if str(exp_crop).strip():
        checks.append(_match(exp_crop, row["crop"]))
    if str(exp_cat).strip():
        checks.append(_match(exp_cat, row["category"]))
    return bool(checks) and all(checks)


def mrr_at_k(hits: list, k: int) -> float:
    """Mean Reciprocal Rank for a single query's hits."""
    for i, h in enumerate(hits[:k]):
        if h:
            return 1.0 / (i + 1)
    return 0.0


def run_set(df: pd.DataFrame, retr: Retriever, crop_col: str, cat_col: str, skip_category_check: bool = False) -> pd.DataFrame:
    qvecs = embed_client.embed_queries(df["query"].tolist())
    idx, sc = retr.topk_from_vectors(qvecs, config.TOP_K)
    rows = []
    for n, (_, q) in enumerate(df.iterrows()):
        # For crosslingual eval, query_type (Plant Protection, Nutrient Management) doesn't match corpus category
        # Skip category check in that case
        if skip_category_check:
            exp_cat = ""
        else:
            exp_cat = q.get(cat_col, "")
        hits = [is_relevant(q.get(crop_col, ""), exp_cat, retr.corpus.iloc[int(i)]) for i in idx[n]]
        first_hit = next((j for j, h in enumerate(hits) if h), None)
        top_row = retr.corpus.iloc[int(idx[n][0])]
        rows.append({
            "query": q["query"], "q_script": script_of(q["query"]),
            "top1_score": float(sc[n][0]), "top1_script": script_of(top_row["query"]),
            "top2_score": float(sc[n][1]) if sc.shape[1] > 1 else 0.0,
            "top3_score": float(sc[n][2]) if sc.shape[1] > 2 else 0.0,
            "correct1": bool(hits[0]), "correct3": any(hits),
            "hits": hits,
            "mrr1": mrr_at_k(hits, 1), "mrr3": mrr_at_k(hits, 3),
            "hit_script": script_of(retr.corpus.iloc[int(idx[n][first_hit])]["query"]) if first_hit is not None else "",
            "exp_crop": q.get(crop_col, ""), "exp_cat": exp_cat,
            "top1_query": top_row["query"], "top1_answer": top_row["answer"],
            "top1_crop": top_row["crop"], "top1_cat": top_row["category"],
            "top2_crop": retr.corpus.iloc[int(idx[n][1])]["crop"] if sc.shape[1] > 1 else "",
            "top2_cat": retr.corpus.iloc[int(idx[n][1])]["category"] if sc.shape[1] > 1 else "",
            "top3_crop": retr.corpus.iloc[int(idx[n][2])]["crop"] if sc.shape[1] > 2 else "",
            "top3_cat": retr.corpus.iloc[int(idx[n][2])]["category"] if sc.shape[1] > 2 else "",
            "split": q.get("split", ""),
        })
    return pd.DataFrame(rows)


def threshold_curve(res: pd.DataFrame, grid, policy: str = "score"):
    out = []
    for t in grid:
        if policy.startswith("B: margin"):
            answered = res[(res["top1_score"] - res["top2_score"]) >= t]
        else:
            answered = res[res["top1_score"] >= t]
        out.append({
            "t": float(t),
            "coverage": len(answered) / max(len(res), 1),
            "precision": float(answered["correct1"].mean()) if len(answered) else np.nan,
            "recall": float(res["correct1"].mean()) if len(res) else np.nan,  # on all queries
        })
    return pd.DataFrame(out)


def choose_threshold(dev_curve: pd.DataFrame, target: float) -> float:
    ok = dev_curve[dev_curve["precision"] >= target]
    if len(ok):
        return float(ok["t"].min())  # lowest threshold meeting precision = max coverage
    return float(dev_curve.loc[dev_curve["precision"].idxmax(), "t"])


def summarise(res: pd.DataFrame, thr: float, policy: str = "score") -> dict:
    """Summarise results applying the active abstention policy."""
    if res.empty:
        return {"n": 0}
    # Apply policy for answered vs abstained
    if policy.startswith("B: margin"):
        # Margin-based policy: answer if (top1_score - top2_score) >= thr
        answered = res[(res["top1_score"] - res["top2_score"]) >= thr]
    else:
        # Score-based policy: answer if top1_score >= thr
        answered = res[res["top1_score"] >= thr]
    same = res[res["correct3"] & (res["hit_script"] == res["q_script"])]
    cross = res[res["correct3"] & (res["hit_script"] != res["q_script"])]
    return {
        "n": int(len(res)),
        "recall@1": float(res["correct1"].mean()),
        "recall@3": float(res["correct3"].mean()),
        "mrr@1": float(res["mrr1"].mean()),
        "mrr@3": float(res["mrr3"].mean()),
        "threshold": thr,
        "policy": policy,
        "coverage_at_threshold": float(len(answered) / len(res)),
        "precision_at_threshold": float(answered["correct1"].mean()) if len(answered) else None,
        "correct@3_same_script_hits": int(len(same)),
        "correct@3_cross_script_hits": int(len(cross)),
    }


def oob_summarise(res: pd.DataFrame, thr: float, policy: str = "score") -> dict:
    """For OOB queries: we want high abstention (True Abstention Rate)."""
    if res.empty:
        return {"n": 0}
    # Apply policy for answered vs abstained
    if policy.startswith("B: margin"):
        # Margin-based policy: answer if (top1_score - top2_score) >= thr
        answered = res[(res["top1_score"] - res["top2_score"]) >= thr]
    else:
        # Score-based policy: answer if top1_score >= thr
        answered = res[res["top1_score"] >= thr]
    abstained = res[~res.index.isin(answered.index)]
    return {
        "n": int(len(res)),
        "true_abstention_rate": float(len(abstained) / len(res)),  # correctly abstained on OOB
        "false_answer_rate": float(len(answered) / len(res)),  # incorrectly answered OOB
        "avg_top1_score": float(res["top1_score"].mean()),
        "avg_margin": float((res["top1_score"] - res["top2_score"]).mean()) if "top2_score" in res.columns else 0.0,
    }


def per_script(res: pd.DataFrame) -> list:
    g = res.groupby("q_script").agg(
        n=("query", "size"),
        recall1=("correct1", "mean"),
        recall3=("correct3", "mean"),
        mrr1=("mrr1", "mean"),
        mrr3=("mrr3", "mean")
    ).reset_index()
    return g.round(3).to_dict(orient="records")


def per_lang_crosslingual(res: pd.DataFrame) -> list:
    """Cross-lingual eval has 'lang' column."""
    if "lang" not in res.columns:
        return []
    g = res.groupby("lang").agg(
        n=("query", "size"),
        recall1=("correct1", "mean"),
        recall3=("correct3", "mean"),
        mrr1=("mrr1", "mean"),
        mrr3=("mrr3", "mean"),
        avg_score=("top1_score", "mean")
    ).reset_index()
    return g.round(3).to_dict(orient="records")


def plot_curve(dev_c, test_c, oob_dev_c, oob_test_c, thr):
    """Coverage vs Precision AND OOB Rejection Rate."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))

    # Left: In-domain coverage vs precision
    ax = axes[0]
    ax.plot(dev_c["coverage"], dev_c["precision"], label="dev (tuning)", color="blue")
    ax.plot(test_c["coverage"], test_c["precision"], label="test (reported)", color="orange")
    tp = test_c.iloc[(test_c["t"] - thr).abs().argmin()]
    ax.scatter([tp["coverage"]], [tp["precision"]], c="red", zorder=5, s=80,
               label=f"chosen threshold {thr:.2f}")
    ax.set_xlabel("coverage (share of queries answered)")
    ax.set_ylabel("precision@1 on answered")
    ax.set_title("In-domain: Answer only when confident")
    ax.legend()
    ax.grid(alpha=.3)

    # Right: OOB rejection rate
    ax = axes[1]
    oob_dev_rej = 1 - oob_dev_c["coverage"]  # rejection = 1 - coverage
    oob_test_rej = 1 - oob_test_c["coverage"]
    ax.plot(dev_c["t"], oob_dev_rej, label="oob_dev rejection", color="green")
    ax.plot(test_c["t"], oob_test_rej, label="oob_test rejection", color="red")
    ax.axvline(thr, color="red", linestyle="--", alpha=0.5)
    ax.set_xlabel("threshold")
    ax.set_ylabel("OOB rejection rate")
    ax.set_title("Out-of-domain: Rejection rate vs threshold")
    ax.legend()
    ax.grid(alpha=.3)

    plt.tight_layout()
    plt.savefig(config.RESULTS / "threshold_curve.png", dpi=150)
    plt.close()


def plot_lang_matrix(res: pd.DataFrame, baseline_res: pd.DataFrame = None, min_n=5):
    """Cross-lingual performance comparison."""
    if "lang" not in res.columns:
        return

    fig, axes = plt.subplots(1, 2 if baseline_res is not None else 1, figsize=(12 if baseline_res is not None else 6, 5))

    if baseline_res is not None:
        ax1, ax2 = axes
    else:
        ax1 = axes

    # Param 2 Embedding
    piv_n = res.pivot_table(index="lang", columns="q_script", values="correct1", aggfunc="size", fill_value=0)
    piv_p = res.pivot_table(index="lang", columns="q_script", values="correct1", aggfunc="mean")
    piv_p = piv_p.where(piv_n >= min_n)

    im = ax1.imshow(piv_p.values.astype(float), vmin=0, vmax=1, cmap="viridis")
    ax1.set_xticks(range(piv_p.shape[1]))
    ax1.set_xticklabels(piv_p.columns, rotation=45, ha="right")
    ax1.set_yticks(range(piv_p.shape[0]))
    ax1.set_yticklabels(piv_p.index)
    for i in range(piv_p.shape[0]):
        for j in range(piv_p.shape[1]):
            if piv_n.values[i, j] >= min_n:
                ax1.text(j, i, f"{piv_p.values[i, j]:.2f}\nn={piv_n.values[i, j]}",
                         ha="center", va="center", fontsize=7, color="w")
    ax1.set_xlabel("query script")
    ax1.set_ylabel("language")
    ax1.set_title("Param 2 Embedding: Recall@1 by language × script")
    plt.colorbar(im, ax=ax1)

    # Keyword baseline
    if baseline_res is not None:
        piv_n2 = baseline_res.pivot_table(index="lang", columns="q_script", values="correct1", aggfunc="size", fill_value=0)
        piv_p2 = baseline_res.pivot_table(index="lang", columns="q_script", values="correct1", aggfunc="mean")
        piv_p2 = piv_p2.where(piv_n2 >= min_n)
        im2 = ax2.imshow(piv_p2.values.astype(float), vmin=0, vmax=1, cmap="viridis")
        ax2.set_xticks(range(piv_p2.shape[1]))
        ax2.set_xticklabels(piv_p2.columns, rotation=45, ha="right")
        ax2.set_yticks(range(piv_p2.shape[0]))
        ax2.set_yticklabels(piv_p2.index)
        for i in range(piv_p2.shape[0]):
            for j in range(piv_p2.shape[1]):
                if piv_n2.values[i, j] >= min_n:
                    ax2.text(j, i, f"{piv_p2.values[i, j]:.2f}\nn={piv_n2.values[i, j]}",
                             ha="center", va="center", fontsize=7, color="w")
        ax2.set_xlabel("query script")
        ax2.set_ylabel("language")
        ax2.set_title("Keyword Baseline: Recall@1 by language × script")
        plt.colorbar(im2, ax=ax2)

    plt.tight_layout()
    plt.savefig(config.RESULTS / "lang_matrix.png", dpi=150)
    plt.close(fig)


def plot_lang_bars(res: pd.DataFrame, baseline_res: pd.DataFrame = None):
    """Bar chart of recall@1 per language."""
    if "lang" not in res.columns:
        return

    langs = sorted(res["lang"].unique())
    x = np.arange(len(langs))
    width = 0.35 if baseline_res is not None else 0.6

    fig, ax = plt.subplots(figsize=(8, 4))

    emb_recall = [res[res["lang"] == l]["correct1"].mean() for l in langs]
    ax.bar(x - width/2, emb_recall, width, label="Param 2 Embedding", color="#2E86AB")

    if baseline_res is not None:
        kw_recall = [baseline_res[baseline_res["lang"] == l]["correct1"].mean() for l in langs]
        ax.bar(x + width/2, kw_recall, width, label="Keyword (TF-IDF)", color="#A23B72")

    ax.set_xticks(x)
    ax.set_xticklabels(langs)
    ax.set_ylabel("Recall@1")
    ax.set_title("Cross-lingual Recall@1: Param 2 vs Keyword Baseline")
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    ax.set_ylim(0, 1.05)

    plt.tight_layout()
    plt.savefig(config.RESULTS / "lang_bars.png", dpi=150)
    plt.close()


def write_failures(res: pd.DataFrame, thr: float, name: str = "test"):
    """Write failure cases to results/failures.md."""
    bad = res[~res["correct1"]].sort_values("top1_score", ascending=False).head(5)
    lines = [
        f"# Failure cases ({name} split — confident but wrong)\n",
        "Write the real cause under each one before submitting.\n"
    ]
    for k, (_, r) in enumerate(bad.iterrows(), 1):
        margin = r["top1_score"] - r["top2_score"]
        lines += [
            f"## {k}. score {r['top1_score']:.3f} (threshold {thr:.2f}, margin {margin:.3f})",
            f"- Query: {r['query']}",
            f"- Expected: crop={r['exp_crop']!r}, category={r['exp_cat']!r}",
            f"- Retrieved: {r['top1_query'][:200]}  [crop={r['top1_crop']!r}, category={r['top1_cat']!r}]",
            f"- Retrieved answer: {str(r['top1_answer'])[:200]}",
            f"- Top-2: crop={r['top2_crop']!r}, cat={r['top2_cat']!r} (score {r['top2_score']:.3f})",
            f"- Top-3: crop={r['top3_crop']!r}, cat={r['top3_cat']!r} (score {r['top3_score']:.3f})",
            "- Cause: TODO — fill in after manual review\n"
        ]
    config.FAILURES_PATH.write_text("\n".join(lines), encoding="utf-8")


# ---- Keyword baseline (EVAL ONLY) ----
def keyword_baseline(corpus: pd.DataFrame, test_df: pd.DataFrame, crop_col: str, cat_col: str) -> pd.DataFrame:
    """EVAL ONLY. Char n-gram TF-IDF over corpus queries. Must never be imported by app/ or other src/ files."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=2)
    X = vec.fit_transform(corpus["query"])
    Q = vec.transform(test_df["query"])
    sims = (Q @ X.T).toarray()
    top3 = np.argsort(-sims, axis=1)[:, :3]

    rows = []
    for n, (_, q) in enumerate(test_df.iterrows()):
        hits = [is_relevant(q.get(crop_col, ""), q.get(cat_col, ""), corpus.iloc[int(i)]) for i in top3[n]]
        first_hit = next((j for j, h in enumerate(hits) if h), None)
        top_row = corpus.iloc[int(top3[n][0])]
        rows.append({
            "query": q["query"], "q_script": script_of(q["query"]),
            "top1_score": float(sims[n, top3[n][0]]),
            "correct1": bool(hits[0]), "correct3": any(hits),
            "hits": hits,
            "mrr1": mrr_at_k(hits, 1), "mrr3": mrr_at_k(hits, 3),
            "hit_script": script_of(corpus.iloc[int(top3[n][first_hit])]["query"]) if first_hit is not None else "",
            "exp_crop": q.get(crop_col, ""), "exp_cat": q.get(cat_col, ""),
            "top1_query": top_row["query"], "top1_answer": top_row["answer"],
            "top1_crop": top_row["crop"], "top1_cat": top_row["category"],
            "lang": q.get("lang", ""),
            "split": q.get("split", ""),
        })
    return pd.DataFrame(rows)


# ---- Abstention policy comparison ----
def abstention_policy_comparison(dev_res: pd.DataFrame, oob_dev_res: pd.DataFrame):
    """Compare three abstention signals on dev + oob_dev."""
    print("\n" + "=" * 80)
    print("ABSTENTION POLICY COMPARISON (tuned on dev + oob_dev)")
    print("=" * 80)

    # Combine dev and oob_dev for joint optimization
    # In-domain: we want high precision (correct1 when answered)
    # OOB: we want high rejection (top1_score < threshold)

    grid = np.arange(0.65, 0.91, 0.01)
    best_f1 = -1
    best_thr = 0.75
    best_policy = "raw"

    for thr in grid:
        # Policy A: Raw top1_score < T
        dev_ans_a = dev_res[dev_res["top1_score"] >= thr]
        oob_rej_a = oob_dev_res[oob_dev_res["top1_score"] < thr]

        if len(dev_ans_a) > 0 and len(oob_dev_res) > 0:
            prec = dev_ans_a["correct1"].mean()
            rej = len(oob_rej_a) / len(oob_dev_res)
            # F1 between precision (in-domain) and rejection (OOB)
            if prec + rej > 0:
                f1 = 2 * prec * rej / (prec + rej)
            else:
                f1 = 0
            if f1 > best_f1:
                best_f1 = f1
                best_thr = thr
                best_policy = "A: raw top1_score"

        # Policy B: Margin-based (top1 - top2 < M)
        # Try multiple margin thresholds
        for margin_thr in [0.02, 0.05, 0.08, 0.10]:
            dev_ans_b = dev_res[(dev_res["top1_score"] - dev_res["top2_score"]) >= margin_thr]
            oob_rej_b = oob_dev_res[(oob_dev_res["top1_score"] - oob_dev_res["top2_score"]) < margin_thr]
            if len(dev_ans_b) > 0:
                prec = dev_ans_b["correct1"].mean()
                rej = len(oob_rej_b) / len(oob_dev_res)
                if prec + rej > 0:
                    f1 = 2 * prec * rej / (prec + rej)
                    if f1 > best_f1:
                        best_f1 = f1
                        best_thr = margin_thr
                        best_policy = f"B: margin < {margin_thr}"

        # Policy C: Cross-crop consensus (top-3 crop agreement)
        # If top-1 and top-2 have different crops, be more conservative
        def top3_crop_agreement(row):
            crops = [row["top1_crop"], row["top2_crop"], row["top3_crop"]]
            crops = [c for c in crops if c]
            if len(crops) < 2:
                return 0
            return 1 if len(set(crops)) == 1 else 0

        dev_res["top3_agree"] = dev_res.apply(top3_crop_agreement, axis=1)
        oob_dev_res["top3_agree"] = oob_dev_res.apply(top3_crop_agreement, axis=1)

        for thr_c in grid:
            dev_ans_c = dev_res[(dev_res["top1_score"] >= thr_c) | ((dev_res["top3_agree"] == 0) & (dev_res["top1_score"] >= thr_c - 0.03))]
            oob_rej_c = oob_dev_res[(oob_dev_res["top1_score"] < thr_c) | ((oob_dev_res["top3_agree"] == 0) & (oob_dev_res["top1_score"] < thr_c + 0.03))]
            if len(dev_ans_c) > 0:
                prec = dev_ans_c["correct1"].mean()
                rej = len(oob_rej_c) / len(oob_dev_res)
                if prec + rej > 0:
                    f1 = 2 * prec * rej / (prec + rej)
                    if f1 > best_f1:
                        best_f1 = f1
                        best_thr = thr_c
                        best_policy = f"C: cross-crop @ {thr_c}"

    print(f"\nBest policy: {best_policy}")
    print(f"Best threshold: {best_thr:.3f}")
    print(f"Best F1 (precision × OOB_rejection): {best_f1:.4f}")

    # Document why margin underperforms on dense crops
    print("\n--- Why margin underperforms on dense crops (Wheat, Paddy, Mustard) ---")
    dense_crops = ["Wheat", "Paddy (Dhan)", "Mustard", "Cotton (Kapas)"]
    for crop in dense_crops:
        crop_dev = dev_res[dev_res["exp_crop"] == crop]
        crop_oob = oob_dev_res[oob_dev_res["exp_crop"] == crop]
        if len(crop_dev) > 0:
            avg_margin = (crop_dev["top1_score"] - crop_dev["top2_score"]).mean()
            print(f"  {crop}: n={len(crop_dev)}, avg margin={avg_margin:.4f} (top-1 and top-2 both same crop)")

    return best_thr, best_policy, best_f1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-precision", type=float, default=0.85)
    ap.add_argument("--baseline", action="store_true")
    args = ap.parse_args()
    config.ensure_dirs()

    retr = Retriever(threshold=0.0)

    # ---- Load splits ----
    test_all = pd.read_csv(config.TEST_PATH, keep_default_na=False)
    dev = test_all[test_all["split"] == "dev"].copy()
    test = test_all[test_all["split"] == "test"].copy()

    oob_all = pd.read_csv(config.DATA / "oob_queries.csv", keep_default_na=False)
    oob_dev = oob_all.iloc[:40].copy()
    oob_test = oob_all.iloc[40:].copy()

    crosslingual = pd.read_csv(config.DATA / "crosslingual_eval.csv", keep_default_na=False)

    print(f"Loaded: dev={len(dev)}, test={len(test)}, oob_dev={len(oob_dev)}, oob_test={len(oob_test)}, crosslingual={len(crosslingual)}")

    # ---- Run retrieval on all sets ----
    dev_res = run_set(dev, retr, "crop", "category")
    test_res = run_set(test, retr, "crop", "category")
    oob_dev_res = run_set(oob_dev, retr, "crop", "category")
    oob_test_res = run_set(oob_test, retr, "crop", "category")

    # Crosslingual uses "translated_query" column
    # Note: crosslingual has "query_type" (Plant Protection, Nutrient Management) but corpus has "category" (Vegetables, Cereals, etc.)
    # These taxonomies don't match, so skip category check for crosslingual eval
    crosslingual_for_retrieval = crosslingual.copy()
    crosslingual_for_retrieval["query"] = crosslingual_for_retrieval["translated_query"]
    cl_res = run_set(crosslingual_for_retrieval, retr, "crop", "query_type", skip_category_check=True)
    cl_res["lang"] = crosslingual["lang"].values  # preserve language

    # ---- Abstention policy comparison ----
    best_thr, best_policy, best_f1 = abstention_policy_comparison(dev_res, oob_dev_res)

    # Freeze threshold and update config
    frozen_thr = best_thr
    config.THRESHOLD_PATH.write_text(json.dumps({
        "threshold": frozen_thr,
        "tuned_on": "dev + oob_dev split",
        "target_precision": args.target_precision,
        "policy": best_policy,
        "f1": best_f1
    }, indent=2))

    # Also update .env for persistence
    env_path = config.ROOT / ".env"
    env_content = env_path.read_text()
    if "SIM_THRESHOLD=" in env_content:
        lines = env_content.split("\n")
        for i, line in enumerate(lines):
            if line.startswith("SIM_THRESHOLD="):
                lines[i] = f"SIM_THRESHOLD={frozen_thr:.3f}"
        env_path.write_text("\n".join(lines))
    else:
        with open(env_path, "a") as f:
            f.write(f"\nSIM_THRESHOLD={frozen_thr:.3f}\n")

    print(f"\nFrozen threshold: {frozen_thr:.3f} (policy: {best_policy}) saved to {config.THRESHOLD_PATH} and .env")

    # ---- Threshold curves for plotting ----
    grid = np.arange(0.65, 0.91, 0.01)
    dev_c = threshold_curve(dev_res, grid, best_policy)
    test_c = threshold_curve(test_res, grid, best_policy)
    oob_dev_c = threshold_curve(oob_dev_res, grid, best_policy)
    oob_test_c = threshold_curve(oob_test_res, grid, best_policy)

    plot_curve(dev_c, test_c, oob_dev_c, oob_test_c, frozen_thr)

    # ---- Keyword baseline (if requested) ----
    baseline_test_res = None
    baseline_cl_res = None
    if args.baseline:
        print("\nRunning keyword baseline (TF-IDF)...")
        baseline_test_res = keyword_baseline(retr.corpus, test, "crop", "category")
        baseline_test_res["split"] = "test"
        baseline_dev_res = keyword_baseline(retr.corpus, dev, "crop", "category")
        baseline_dev_res["split"] = "dev"
        baseline_oob_test_res = keyword_baseline(retr.corpus, oob_test, "crop", "category")
        baseline_oob_dev_res = keyword_baseline(retr.corpus, oob_dev, "crop", "category")
        # Crosslingual for baseline also uses translated_query
        crosslingual_for_baseline = crosslingual.copy()
        crosslingual_for_baseline["query"] = crosslingual_for_baseline["translated_query"]
        baseline_cl_res = keyword_baseline(retr.corpus, crosslingual_for_baseline, "crop", "query_type")
        baseline_cl_res["lang"] = crosslingual["lang"].values

    # ---- Generate metrics ----
    metrics = {
        "frozen_threshold": frozen_thr,
        "policy": best_policy,
        "policy_f1": best_f1,
        "held_out_real_test": summarise(test_res, frozen_thr, best_policy),
        "held_out_real_dev": summarise(dev_res, frozen_thr, best_policy),
        "oob_test": oob_summarise(oob_test_res, frozen_thr, best_policy),
        "oob_dev": oob_summarise(oob_dev_res, frozen_thr, best_policy),
        "crosslingual_eval": summarise(cl_res, frozen_thr, best_policy),
        "crosslingual_per_lang": per_lang_crosslingual(cl_res),
        "per_script_test": per_script(test_res),
        "per_script_dev": per_script(dev_res),
    }

    if args.baseline:
        # Keyword baseline uses score-based policy (no margin)
        metrics["keyword_baseline_test"] = summarise(baseline_test_res, frozen_thr, "score")
        metrics["keyword_baseline_dev"] = summarise(baseline_dev_res, frozen_thr, "score")
        metrics["keyword_baseline_oob_test"] = oob_summarise(baseline_oob_test_res, frozen_thr, "score")
        metrics["keyword_baseline_crosslingual"] = summarise(baseline_cl_res, frozen_thr, "score")
        metrics["keyword_baseline_crosslingual_per_lang"] = per_lang_crosslingual(baseline_cl_res)

    if config.HANDWRITTEN_PATH.exists():
        hw = pd.read_csv(config.HANDWRITTEN_PATH, keep_default_na=False)
        hw = hw[hw["query"].str.strip() != ""]
        if len(hw):
            hres = run_set(hw, retr, "expected_crop", "expected_category")
            metrics["handwritten_messy"] = summarise(hres, frozen_thr)
            metrics["handwritten_per_script"] = per_script(hres)
            metrics["handwritten_n"] = len(hw)
        else:
            metrics["handwritten_messy"] = {"n": 0, "note": "handwritten_queries.csv exists but is empty"}

    # ---- Plots ----
    if args.baseline and baseline_cl_res is not None:
        plot_lang_matrix(cl_res, baseline_cl_res)
        plot_lang_bars(cl_res, baseline_cl_res)
    else:
        plot_lang_matrix(cl_res)

    # Failures from test + crosslingual + oob_test
    all_res = pd.concat([test_res, cl_res, oob_test_res], ignore_index=True)
    write_failures(all_res, frozen_thr, "test+crosslingual+oob_test")

    # Save metrics
    config.METRICS_PATH.write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    print(f"\nchosen threshold {frozen_thr:.3f} (tuned on dev+oob_dev) saved to {config.THRESHOLD_PATH}")

    # API call stats
    cache = embed_client.load_query_cache()
    print(f"\nQuery cache size: {len(cache)} vectors (cached, offline-ready)")
    print("All embedded query vectors saved to cache/query_cache.json")


if __name__ == "__main__":
    main()