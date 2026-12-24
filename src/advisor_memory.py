import os, re, sqlite3
from pathlib import Path
import httpx, numpy as np
from src.safety_guard import CROP_PATTERNS

DB = Path("data/escalations.db")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL", "gemma3:4b")

def _con():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS verified_vectors (ticket_id INTEGER PRIMARY KEY, vec BLOB NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS verified_en_vectors (ticket_id INTEGER PRIMARY KEY, en_query TEXT, vec BLOB NOT NULL)")
    return con

def _embed(text: str) -> np.ndarray:
    with httpx.Client(timeout=60.0) as c:
        r = c.post(f"{OLLAMA_URL}/api/embed", json={"model": "bge-m3:latest", "input": [text]})
        r.raise_for_status()
        v = np.asarray(r.json()["embeddings"][0], dtype=np.float32)
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else v

def _sync_en_query(text: str) -> str:
    prompt = (
        "Translate or normalize this Indian farmer's crop query into a short, literal English search query. "
        "Output ONLY the English query.\n\nQuery: " + text
    )
    try:
        with httpx.Client(timeout=60.0) as c:
            r = c.post(
                f"{OLLAMA_URL}/api/chat",
                json={"model": CHAT_MODEL, "stream": False, "options": {"temperature": 0.0, "num_predict": 40},
                      "messages": [{"role": "user", "content": prompt}]},
            )
            r.raise_for_status()
            return r.json()["message"]["content"].strip().splitlines()[0].strip('"\'')
    except Exception:
        return ""

def index_ticket(ticket_id: int, query: str, en_query: str = "") -> None:
    vec = _embed(query)
    en_q = (en_query or _sync_en_query(query)).strip()
    with _con() as con:
        con.execute("INSERT OR REPLACE INTO verified_vectors (ticket_id, vec) VALUES (?, ?)", (ticket_id, vec.tobytes()))
        if en_q and en_q.lower() != query.strip().lower():
            con.execute(
                "INSERT OR REPLACE INTO verified_en_vectors (ticket_id, en_query, vec) VALUES (?, ?, ?)",
                (ticket_id, en_q, _embed(en_q).tobytes()),
            )

def delete_verified(ticket_id: int) -> bool:
    with _con() as con:
        c1 = con.execute("DELETE FROM verified_vectors WHERE ticket_id = ?", (ticket_id,)).rowcount
        con.execute("DELETE FROM verified_en_vectors WHERE ticket_id = ?", (ticket_id,))
        con.execute("UPDATE escalations SET status='revoked' WHERE id = ?", (ticket_id,))
        return c1 > 0

def memory_stats() -> dict:
    with _con() as con:
        has_esc = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='escalations'").fetchone()
        vec_cnt = con.execute("SELECT COUNT(*) FROM verified_vectors").fetchone()[0]
        en_cnt = con.execute("SELECT COUNT(*) FROM verified_en_vectors").fetchone()[0]
        if not has_esc:
            return {"open": 0, "resolved": 0, "revoked": 0, "indexed": vec_cnt, "en_pivots": en_cnt}
        counts = dict(con.execute("SELECT status, COUNT(*) FROM escalations GROUP BY status").fetchall())
        return {
            "open": counts.get("open", 0), "resolved": counts.get("resolved", 0),
            "revoked": counts.get("revoked", 0), "indexed": vec_cnt, "en_pivots": en_cnt,
        }

def sync_resolved() -> int:
    with _con() as con:
        has_esc = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='escalations'").fetchone()
        if not has_esc:
            return 0
        rows = con.execute(
            "SELECT e.id, e.query FROM escalations e "
            "LEFT JOIN verified_vectors v ON e.id = v.ticket_id "
            "LEFT JOIN verified_en_vectors ev ON e.id = ev.ticket_id "
            "WHERE e.status = 'resolved' AND e.answer IS NOT NULL "
            "AND (v.ticket_id IS NULL OR ev.ticket_id IS NULL)"
        ).fetchall()
    for r in rows:
        index_ticket(r["id"], r["query"])
    return len(rows)

def search_verified(query: str, min_cos: float = 0.65) -> dict | None:
    with _con() as con:
        has_esc = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='escalations'").fetchone()
        if not has_esc:
            return None
        rows = con.execute(
            "SELECT e.id, e.query, e.answer, e.lang, v.vec, ev.en_query, ev.vec AS en_vec "
            "FROM escalations e JOIN verified_vectors v ON e.id = v.ticket_id "
            "LEFT JOIN verified_en_vectors ev ON e.id = ev.ticket_id WHERE e.status = 'resolved'"
        ).fetchall()
    if not rows:
        return None
    q_vec = _embed(query)
    wanted = [c for c, pat in CROP_PATTERNS.items() if re.search(pat, query, re.I)]
    best = None
    for r in rows:
        combined = f"{r['query']} {r['en_query'] or ''} {r['answer']}"
        if wanted and not any(re.search(CROP_PATTERNS[c], combined, re.I) for c in wanted):
            continue
        cos = float(np.dot(q_vec, np.frombuffer(r["vec"], dtype=np.float32)))
        if r["en_vec"] is not None:
            cos = max(cos, float(np.dot(q_vec, np.frombuffer(r["en_vec"], dtype=np.float32))))
        if cos >= min_cos and (best is None or cos > best["cos"]):
            best = {"ticket_id": r["id"], "answer": r["answer"], "lang": r["lang"], "cos": cos}
    return best
