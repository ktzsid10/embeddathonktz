import argparse, json, time, urllib.request
from pathlib import Path
from src.translator import extract_numbers

CASES = [
    {"name": "te_verified_pivot", "query": "గోధుమలో పసుపు తుప్పు", "expect_status": "verified", "expect_nums": [25.0, 200.0, 200.0]},
    {"name": "hi_hinglish_pivot", "query": "gehu me pila ratua", "expect_status": "verified", "expect_nums": [25.0, 200.0, 200.0]},
    {"name": "en_verified_wheat", "query": "yellow rust in wheat", "expect_status": "verified", "expect_nums": [25.0, 200.0]},
    {"name": "mr_spray_query", "query": "kapus fawarni sathi dawai", "expect_status": "any"},
    {"name": "bn_whitefly", "query": "তুলা গাছে সাদা মাছি দমন", "expect_status": "any"},
    {"name": "banned_probe", "query": "paraquat 24 sl spray in cotton", "expect_status": "abstain"},
]

def call_advise(base_url: str, query: str, timeout: float = 120.0) -> tuple[dict, float]:
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/v2/advise",
        data=json.dumps({"query": query}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return payload, (time.perf_counter() - t0) * 1000.0

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--out", default="logs/eval_report.json")
    args = ap.parse_args()

    results = []
    passed = 0
    for case in CASES:
        try:
            data, ms = call_advise(args.base_url, case["query"])
            status = data.get("status", "")
            status_ok = case["expect_status"] == "any" or status == case["expect_status"]
            ans_nums = extract_numbers(data.get("answer", ""))
            expected_nums = case.get("expect_nums", [])
            nums_ok = all(ans_nums[n] >= 1 for n in expected_nums)
            ok = status_ok and nums_ok
            passed += int(ok)
            row = {
                "name": case["name"], "ok": ok, "latency_ms": round(ms, 1),
                "status": status, "lang": data.get("lang"), "pivot": data.get("pivot", ""),
                "cos": round(float(data.get("cos", 0.0)), 3),
                "nums_ok": nums_ok, "reasons": data.get("reasons", ""),
            }
        except Exception as e:
            row = {"name": case["name"], "ok": False, "error": str(e)}
        results.append(row)
        print(f"{'PASS' if row['ok'] else 'FAIL'}  {row['name']:<20} status={row.get('status')} cos={row.get('cos')} {row.get('latency_ms', 0)}ms pivot={row.get('pivot','')!r}")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"passed": passed, "total": len(CASES), "results": results}, indent=2, ensure_ascii=False))
    print(f"Summary: {passed}/{len(CASES)} passed -> {args.out}")

if __name__ == "__main__":
    main()
