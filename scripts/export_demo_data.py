import json
from pathlib import Path
from fastapi.testclient import TestClient
from src.api import app

OUT = Path("frontend/public/demo")
PRESETS = [
    "\u0917\u0947\u0939\u0942\u0902 \u092e\u0947\u0902 \u092a\u0940\u0932\u093e \u0930\u0924\u0941\u0906 \u0930\u094b\u0917",
    "cotton leaf curl whitefly spray dosage",
    "asked for plant protection",
    "dragon fruit export subsidy",
]
PROVIDERS = ["ollama_bge_m3", "ollama_qwen3"]

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with TestClient(app) as c:
        c.get("/health").raise_for_status()
        snap = {"search": {p: {} for p in PROVIDERS}, "arena": {}, "load_sim": {}}
        for p in PROVIDERS:
            for q in PRESETS:
                print(f"Search [{p}]: {q[:35]}", flush=True)
                r = c.post("/search", json={"query": q, "provider": p, "top_k": 5})
                r.raise_for_status()
                snap["search"][p][q] = r.json()
            print(f"Load sim [{p}]...", flush=True)
            lr = c.post("/simulate/load", json={"requests": 24, "provider": p, "use_cache": True})
            lr.raise_for_status()
            snap["load_sim"][p] = lr.json()
        for q in PRESETS:
            snap["arena"][q] = {"query": q, "results": {p: snap["search"][p][q] for p in PROVIDERS}}
        eval_data = c.get("/eval/summary").json()

    (OUT / "snapshots.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "eval_summary.json").write_text(json.dumps(eval_data, indent=2), encoding="utf-8")
    umap_raw = json.loads(Path("cache/umap_3d.json").read_text(encoding="utf-8"))
    umap_min = [
        {"id": d["id"], "x": round(d["x"], 3), "y": round(d["y"], 3), "z": round(d["z"], 3),
         "crop": d["crop"], "query": d["query"][:90]}
        for d in umap_raw
    ]
    (OUT / "umap_3d.json").write_text(json.dumps(umap_min, separators=(",", ":")), encoding="utf-8")
    for f in sorted(OUT.iterdir()):
        print(f" - {f.name}: {f.stat().st_size / 1024:.1f} KB", flush=True)

if __name__ == "__main__":
    main()
