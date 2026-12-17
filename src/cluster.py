"""Phase 6 (optional): group queries into themes and flag unusual weekly growth per district.

    python -m src.cluster [--recent 2] [--baseline 8] [--min-count 5]

This is a SIGNAL for a human supervisor, not a prediction. 'Recent' is relative to the newest date in the data
(KCC exports are historical), so pass --end YYYY-MM-DD to pick a window deliberately.
"""
import argparse
import json

import numpy as np
import pandas as pd
from sklearn.cluster import MiniBatchKMeans

import config


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recent", type=int, default=2, help="weeks in the recent window")
    ap.add_argument("--baseline", type=int, default=8, help="weeks before it used as baseline")
    ap.add_argument("--min-count", type=int, default=5)
    ap.add_argument("--end", default=None, help="last day of the recent window")
    args = ap.parse_args()
    config.ensure_dirs()

    df = pd.read_parquet(config.CORPUS_PATH)
    emb = np.load(config.EMB_PATH)
    k = min(config.N_CLUSTERS, max(2, len(df) // 50))
    km = MiniBatchKMeans(n_clusters=k, random_state=config.RANDOM_SEED, n_init=3, batch_size=1024).fit(emb)
    df["cluster"] = km.labels_

    info = {}
    for c in range(k):
        members = np.where(km.labels_ == c)[0]
        d = ((emb[members] - km.cluster_centers_[c]) ** 2).sum(axis=1)
        near = members[np.argsort(d)[:5]]
        crops = df.loc[members, "crop"].replace("", np.nan).dropna()
        info[c] = {"size": int(len(members)), "top_crop": crops.mode().iloc[0] if len(crops) else "",
                   "label": df.loc[near[0], "query"][:90], "examples": df.loc[near, "query"].str[:140].tolist()}
    config.CLUSTERS_PATH.write_text(json.dumps(info, ensure_ascii=False, indent=2))

    dt = pd.to_datetime(df["date"], errors="coerce")
    if dt.notna().sum() < 50:
        print("Too few valid dates: clusters.json written, weekly signals skipped.")
        return
    df["week"] = dt.dt.to_period("W").dt.start_time
    df = df.dropna(subset=["week"])
    end = pd.Timestamp(args.end) if args.end else df["week"].max() + pd.Timedelta(days=6)
    recent_start = end.to_period("W").start_time - pd.Timedelta(weeks=args.recent - 1)
    base_start = recent_start - pd.Timedelta(weeks=args.baseline)
    recent_weeks = pd.date_range(recent_start, periods=args.recent, freq="7D")
    base_weeks = pd.date_range(base_start, periods=args.baseline, freq="7D")

    cnt = df.groupby(["state", "district", "cluster", "week"]).size()
    out = []
    keys = df.groupby(["state", "district", "cluster"]).size().index
    for key in keys:
        try:
            s = cnt.loc[key]
        except KeyError:
            continue
        rec = np.array([s.get(w, 0) for w in recent_weeks], dtype=float)
        if rec.sum() < args.min_count:
            continue
        base = np.array([s.get(w, 0) for w in base_weeks], dtype=float)
        thr = base.mean() + 2 * max(base.std(), 1.0)
        if rec.mean() >= thr:
            out.append({"state": key[0], "district": key[1], "cluster": int(key[2]), "cluster_label": info[key[2]]["label"],
                        "top_crop": info[key[2]]["top_crop"], "recent_total": int(rec.sum()), "recent_weekly_mean": rec.mean(),
                        "baseline_weekly_mean": base.mean(), "baseline_std": base.std(), "score": rec.mean() - thr})
    sig = pd.DataFrame(out).sort_values("score", ascending=False) if out else pd.DataFrame(
        columns=["state", "district", "cluster", "cluster_label", "top_crop", "recent_total", "recent_weekly_mean",
                 "baseline_weekly_mean", "baseline_std", "score"])
    sig.to_parquet(config.SIGNALS_PATH, index=False)
    print(f"{len(sig)} flagged (district, theme) signals -> {config.SIGNALS_PATH}")
    print(sig.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
