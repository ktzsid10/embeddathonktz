import html, json, unicodedata
from pathlib import Path
import pandas as pd

COLS = ("query", "question", "answer", "response", "text", "crop", "category")
CROP_MAP = {"POULTRY FARM": "Poultry", "Goose": "Poultry (Goose)"}

def clean_text(v):
    if v is None or (isinstance(v, float) and pd.isna(v)): return ""
    s, prev = str(v), None
    while prev != s: prev, s = s, html.unescape(s)
    return " ".join(unicodedata.normalize("NFC", s).split()).strip()

def normalize_crop(c):
    s = clean_text(c)
    return CROP_MAP.get(s, s)

def main():
    src, dst = Path("data"), Path("data/v2")
    dst.mkdir(parents=True, exist_ok=True)
    report = {}
    if (src / "corpus.parquet").exists():
        df = pd.read_parquet(src / "corpus.parquet")
        for col in COLS:
            if col in df.columns: df[col] = df[col].map(clean_text)
        if "crop" in df.columns: df["crop"] = df["crop"].map(normalize_crop)
        df.to_parquet(dst / "corpus_clean.parquet", index=False)
        report["corpus.parquet"] = len(df)
    for p in sorted(src.glob("*.csv")):
        df = pd.read_csv(p)
        for col in COLS:
            if col in df.columns: df[col] = df[col].map(clean_text)
        if "crop" in df.columns: df["crop"] = df["crop"].map(normalize_crop)
        df.to_csv(dst / p.name, index=False)
        report[p.name] = len(df)
    (dst / "clean_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(report)

if __name__ == "__main__": main()
