import sqlite3, time
from pathlib import Path

DB = Path("data/escalations.db")

def _con():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS escalations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, created_at INTEGER, farmer_chat_id INTEGER,
        lang TEXT, query TEXT, reason TEXT, cos REAL, status TEXT DEFAULT 'open', answer TEXT
    )""")
    return con

def add_ticket(chat_id: int, query: str, reason: str, cos: float, lang: str) -> int:
    with _con() as con:
        cur = con.execute(
            "INSERT INTO escalations (created_at, farmer_chat_id, lang, query, reason, cos) VALUES (?,?,?,?,?,?)",
            (int(time.time()), chat_id, lang, query, reason, float(cos)),
        )
        return int(cur.lastrowid)

def open_tickets(limit: int = 10) -> list[dict]:
    with _con() as con:
        return [dict(r) for r in con.execute("SELECT * FROM escalations WHERE status='open' ORDER BY id DESC LIMIT ?", (limit,))]

def close_ticket(tid: int, answer: str) -> dict | None:
    with _con() as con:
        row = con.execute("SELECT * FROM escalations WHERE id=?", (tid,)).fetchone()
        if not row:
            return None
        con.execute("UPDATE escalations SET status='resolved', answer=? WHERE id=?", (answer, tid))
        return dict(row)
