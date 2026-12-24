import asyncio, os, tempfile
from pathlib import Path

if Path(".env").exists():
    for _ln in Path(".env").read_text().splitlines():
        if "=" in _ln and not _ln.strip().startswith("#"):
            _k, _v = _ln.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

from telegram import KeyboardButton, ReplyKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
from src.advisor_memory import delete_verified, index_ticket, memory_stats, sync_resolved
from src.advisory_service import resolve_advisory, warmup_models
from src.escalation_store import close_ticket, open_tickets
from src.translator import to_english_query
from src.voice_io import stt, tts

_adv = os.getenv("ADVISOR_CHAT_ID", "0").strip()
ADVISOR_ID = int(_adv) if _adv.lstrip("-").isdigit() else 0
LOC_KB = ReplyKeyboardMarkup(
    [[KeyboardButton("Share Location for Spray Weather", request_location=True)]],
    resize_keyboard=True,
)

async def _send_voice(bot, chat_id: int, text: str, lang: str, state: str = "") -> None:
    with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as f:
        ogg = f.name
    try:
        await tts(text, lang, ogg, state=state)
        with open(ogg, "rb") as audio:
            await bot.send_voice(chat_id=chat_id, voice=audio)
    except Exception as e:
        print("TTS skipped:", e, flush=True)
    finally:
        Path(ogg).unlink(missing_ok=True)

def _format_result(res: dict) -> tuple[str, str]:
    status = res["status"]
    if status == "verified":
        header = f"Verified Agronomist Advisory (Ticket #{res['ticket_id']}):"
        meta = f"verified cos={res['cos']:.3f}" + (f", pivot='{res['pivot']}'" if res.get("pivot") else "")
    elif status == "kcc":
        header = f"{res.get('crop', 'KCC')} ({res.get('state', '')}):"
        meta = f"cos={res['cos']:.3f} >= {res.get('active_floor', 0.0)}" + (
            f", pivot='{res['pivot']}'" if res.get("pivot") else ""
        )
    else:
        header = ""
        meta = f"{res.get('reasons', 'low_confidence')}, cos={res['cos']:.3f}"

    parts = [p for p in [header, res["answer"]] if p]
    if res.get("cautions"):
        parts.append("\n".join(res["cautions"]))
    if res.get("weather"):
        parts.append(res["weather"])
    parts.append(f"[{meta}]")

    spoken = res["answer"] + (f". {res['weather']}" if res.get("weather") else "")
    return "\n\n".join(parts), spoken

async def _answer(update: Update, context: ContextTypes.DEFAULT_TYPE, query: str, lang_hint: str | None = None) -> None:
    msg = update.message
    coords = context.user_data.get("coords")
    res = await resolve_advisory(query, lang_hint=lang_hint, coords=coords, chat_id=msg.chat_id)

    text, spoken = _format_result(res)
    await msg.reply_text(text, reply_markup=LOC_KB)
    await _send_voice(context.bot, msg.chat_id, spoken, res["lang"], state=res.get("state", ""))

    if res["status"] == "abstain" and ADVISOR_ID:
        tid = res["ticket_id"]
        await context.bot.send_message(
            chat_id=ADVISOR_ID,
            text=f"Escalation #{tid}\nQuery: {query}\nReason: {res.get('reasons', '')} (cos={res['cos']:.3f})\nReply: /reply {tid} <verified answer>",
        )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Namaste! Crop sawal likhkar ya voice note bhejkar poochein. Spray se pehle location share karein.",
        reply_markup=LOC_KB,
    )

async def handle_location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    loc = update.message.location
    context.user_data["coords"] = (loc.latitude, loc.longitude)
    from src.safety_guard import spray_weather
    note = await spray_weather(loc.latitude, loc.longitude) or ""
    await update.message.reply_text(f"Location saved.\n{note}", reply_markup=LOC_KB)

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _answer(update, context, update.message.text.strip())

async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    await msg.reply_text("Sun raha hoon...")
    with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as f:
        ogg = f.name
    try:
        await (await msg.voice.get_file()).download_to_drive(custom_path=ogg)
        text, lang = await asyncio.to_thread(stt, ogg)
    finally:
        Path(ogg).unlink(missing_ok=True)
    if not text:
        await msg.reply_text("Awaaz saaf nahi aayi — kripya dobara bolein.")
        return
    await msg.reply_text(f"Suna gaya: {text}")
    await _answer(update, context, text, lang)

async def cmd_tickets(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if ADVISOR_ID and update.effective_chat.id != ADVISOR_ID:
        return
    rows = open_tickets(10)
    txt = "\n".join(f"#{r['id']} [{r['reason']}, cos={r['cos']:.2f}]: {r['query']}" for r in rows)
    await update.message.reply_text(f"Open Tickets:\n{txt}" if rows else "No open tickets.")

async def cmd_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if ADVISOR_ID and update.effective_chat.id != ADVISOR_ID:
        return
    if len(context.args) < 2 or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /reply <id> <verified answer>")
        return
    tid, ans = int(context.args[0]), " ".join(context.args[1:])
    t = close_ticket(tid, ans)
    if not t:
        await update.message.reply_text(f"Ticket #{tid} not found.")
        return
    await context.bot.send_message(chat_id=t["farmer_chat_id"], text=f"Krishi Visheshagya Jawaab (Ticket #{tid}):\n{ans}")
    await _send_voice(context.bot, t["farmer_chat_id"], ans, t.get("lang") or "hi")
    en_q = await to_english_query(t["query"])
    await asyncio.to_thread(index_ticket, tid, t["query"], en_q)
    await update.message.reply_text(f"Resolved Ticket #{tid}, sent text + voice, and indexed (pivot='{en_q}').")

async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if ADVISOR_ID and update.effective_chat.id != ADVISOR_ID:
        return
    st = memory_stats()
    await update.message.reply_text(
        f"KisanSetu Stats:\n• Open tickets: {st['open']}\n• Resolved tickets: {st['resolved']}\n"
        f"• Revoked tickets: {st['revoked']}\n• Indexed verified: {st['indexed']} (en pivots: {st['en_pivots']})"
    )

async def cmd_delete_verified(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if ADVISOR_ID and update.effective_chat.id != ADVISOR_ID:
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /delete_verified <ticket_id>")
        return
    tid = int(context.args[0])
    ok = delete_verified(tid)
    await update.message.reply_text(f"Revoked & removed Ticket #{tid}." if ok else f"Ticket #{tid} not found in verified memory.")

def main() -> None:
    app = Application.builder().token(os.environ["TELEGRAM_BOT_TOKEN"].strip()).concurrent_updates(True).build()
    for cmd, fn in [
        ("start", start), ("tickets", cmd_tickets), ("reply", cmd_reply),
        ("stats", cmd_stats), ("delete_verified", cmd_delete_verified),
    ]:
        app.add_handler(CommandHandler(cmd, fn))
    app.add_handler(MessageHandler(filters.LOCATION, handle_location))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    synced = sync_resolved()
    warm = asyncio.run(warmup_models())
    print(f"KisanSetu Bot v7 (thin) live (advisor={ADVISOR_ID}, synced={synced}, warmup={warm})...", flush=True)
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
