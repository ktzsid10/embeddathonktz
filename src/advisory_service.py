import asyncio, os
import httpx
from src.advisor_memory import search_verified, sync_resolved
from src.escalation_store import add_ticket
from src.lang_utils import abstain_text, detect_lang
from src.safety_guard import SPRAY_RE, get_cautions, pick_safe_hit, spray_weather
from src.translator import localize_advisory, to_english_query

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL", "gemma3:4b")

async def warmup_models() -> dict[str, bool]:
    """Pre-load bge-m3 and gemma3:4b into VRAM on boot to prevent first-query timeouts."""
    status = {"bge-m3": False, "chat": False}
    async with httpx.AsyncClient(timeout=120.0) as c:
        try:
            r = await c.post(f"{OLLAMA_URL}/api/embed", json={"model": "bge-m3:latest", "input": ["warmup"]})
            status["bge-m3"] = r.status_code == 200
        except Exception:
            pass
        try:
            r = await c.post(
                f"{OLLAMA_URL}/api/chat",
                json={"model": CHAT_MODEL, "stream": False, "options": {"num_predict": 1},
                      "messages": [{"role": "user", "content": "ok"}]},
            )
            status["chat"] = r.status_code == 200
        except Exception:
            pass
    return status

async def _search_kcc(query: str, crop_ctx: str) -> tuple[dict, dict | None, str | None]:
    from src.api import SearchRequest, search as api_search
    raw = await asyncio.to_thread(api_search, SearchRequest(query=query, provider="ollama_bge_m3", top_k=5))
    res = raw.model_dump() if hasattr(raw, "model_dump") else dict(raw)
    if res.get("abstain"):
        return res, None, None
    hit, reason = pick_safe_hit(crop_ctx, res.get("hits", []))
    return res, hit, reason

async def resolve_advisory(
    query: str,
    lang_hint: str | None = None,
    coords: tuple[float, float] | None = None,
    chat_id: int = 0,
) -> dict:
    lang = detect_lang(query, hint=lang_hint)

    # 1. Direct verified advisor memory
    ver = await asyncio.to_thread(search_verified, query)
    pivot_used = ""

    # 2. Direct KCC search
    res, hit, safety_reason = ({}, None, None) if ver else await _search_kcc(query, query)

    # 3. English pivot fallback
    if not ver and not hit:
        en_q = await to_english_query(query)
        if en_q and en_q.lower().strip() != query.lower().strip():
            ver = await asyncio.to_thread(search_verified, en_q)
            if ver:
                pivot_used = en_q
            else:
                p_res, p_hit, p_reason = await _search_kcc(en_q, f"{query} {en_q}")
                if p_hit:
                    res, hit, safety_reason, pivot_used = p_res, p_hit, p_reason, en_q

    if ver:
        w_note = await spray_weather(*coords) if (coords and SPRAY_RE.search(ver["answer"])) else None
        loc_ans, loc_w = await localize_advisory(ver["answer"], lang, weather=w_note)
        return {
            "status": "verified", "lang": lang, "ticket_id": ver["ticket_id"],
            "answer": loc_ans, "cautions": get_cautions(ver["answer"]),
            "weather": loc_w, "cos": ver["cos"], "pivot": pivot_used, "state": "",
        }

    cos = res.get("top1_dense_cosine", 0.0)
    if not hit:
        reasons = ", ".join(res.get("abstain_reasons") or ([safety_reason] if safety_reason else ["low_confidence"]))
        tid = add_ticket(chat_id, query, reasons, cos, lang)
        return {
            "status": "abstain", "lang": lang, "ticket_id": tid,
            "answer": abstain_text(lang, tid), "reasons": reasons, "cos": cos,
        }

    w_note = await spray_weather(*coords) if (coords and SPRAY_RE.search(hit.get("answer", ""))) else None
    loc_ans, loc_w = await localize_advisory(hit["answer"], lang, state=hit.get("state", ""), weather=w_note)
    return {
        "status": "kcc", "lang": lang, "crop": hit["crop"], "state": hit.get("state", ""),
        "answer": loc_ans, "cautions": get_cautions(hit["answer"]), "weather": loc_w,
        "cos": cos, "active_floor": res.get("active_floor", 0.0), "pivot": pivot_used,
    }
