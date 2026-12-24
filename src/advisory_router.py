import asyncio
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from src.advisor_memory import delete_verified, index_ticket, memory_stats
from src.advisory_service import resolve_advisory
from src.escalation_store import close_ticket, open_tickets
from src.translator import to_english_query

router = APIRouter(prefix="/v2", tags=["advisory"])

class AdviseRequest(BaseModel):
    query: str
    lang_hint: str | None = None
    lat: float | None = None
    lon: float | None = None

class ReplyRequest(BaseModel):
    answer: str

@router.post("/advise")
async def advise(req: AdviseRequest):
    coords = (req.lat, req.lon) if (req.lat is not None and req.lon is not None) else None
    return await resolve_advisory(req.query.strip(), lang_hint=req.lang_hint, coords=coords, chat_id=0)

@router.get("/tickets")
async def list_tickets(limit: int = 20):
    return {"tickets": open_tickets(limit)}

@router.post("/tickets/{ticket_id}/reply")
async def reply_ticket(ticket_id: int, req: ReplyRequest):
    t = close_ticket(ticket_id, req.answer.strip())
    if not t:
        raise HTTPException(status_code=404, detail=f"Ticket #{ticket_id} not found")
    en_q = await to_english_query(t["query"])
    await asyncio.to_thread(index_ticket, ticket_id, t["query"], en_q)
    return {"resolved": ticket_id, "pivot": en_q}

@router.delete("/verified/{ticket_id}")
async def revoke_verified(ticket_id: int):
    if not delete_verified(ticket_id):
        raise HTTPException(status_code=404, detail=f"Ticket #{ticket_id} not in verified memory")
    return {"revoked": ticket_id}

@router.get("/stats")
async def stats():
    return memory_stats()
