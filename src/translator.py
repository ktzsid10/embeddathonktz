import os, re, unicodedata
from collections import Counter
import httpx
from src.lang_utils import detect_lang

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL", "gemma3:4b")
LANG_NAMES = {
    "en": "simple Indian English", "hi": "simple Hindi (Devanagari script)",
    "mr": "simple Marathi (Devanagari script)", "bn": "simple Bengali (বাংলা script)",
    "te": "simple Telugu (తెలుగు script)", "ta": "simple Tamil (தமிழ் script)",
    "gu": "simple Gujarati (ગુજરાતી script)", "kn": "simple Kannada (ಕನ್ನಡ script)",
    "ml": "simple Malayalam (മലയാളം script)", "pa": "simple Punjabi (Gurmukhi script)",
    "or": "simple Odia (ଓଡ଼ିଆ script)", "ur": "simple Urdu (اردو script)",
}

def extract_numbers(text: str) -> Counter:
    ascii_txt = "".join(str(d) if (d := unicodedata.decimal(c, -1)) >= 0 else c for c in text)
    return Counter(float(m) for m in re.findall(r"\d+(?:\.\d+)?", ascii_txt))

def verify_dosage_integrity(src: str, translated: str) -> bool:
    return extract_numbers(src) == extract_numbers(translated)

async def _call_ollama(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=120.0) as c:
        r = await c.post(
            f"{OLLAMA_URL}/api/chat",
            json={"model": CHAT_MODEL, "stream": False,
                  "options": {"temperature": 0.1, "num_predict": 220},
                  "messages": [{"role": "user", "content": prompt}]},
        )
        r.raise_for_status()
        return r.json()["message"]["content"].strip()

async def _translate(text: str, target_lang: str, state: str = "", strict_numbers: bool = False) -> str:
    clean = re.sub(r"^(answer|ans)\s*[:\-]+\s*", "", text.strip(), flags=re.I)
    if detect_lang(clean, hint="en", state=state) == target_lang:
        return clean
    lang_label = LANG_NAMES.get(target_lang, "simple Indian English")
    base_prompt = (
        f"Translate this verified Indian agricultural advisory into {lang_label}.\n"
        "Rules: Keep EVERY single number, decimal, range, dosage unit (ml, gm, liter, acre), and chemical name exact. "
        "Do NOT add, drop, or round any number. Output ONLY the translated text.\n\n"
        f"Text: {clean}"
    )
    try:
        out = await _call_ollama(base_prompt)
        if not out:
            return clean
        if not strict_numbers or verify_dosage_integrity(clean, out):
            return out
        # Retry once with explicit numeric checklist
        nums = ", ".join(str(int(k) if k.is_integer() else k) for k in extract_numbers(clean).elements())
        retry = await _call_ollama(base_prompt + f"\n\nCRITICAL: Your output MUST contain these exact numbers (and no others): {nums}")
        if retry and verify_dosage_integrity(clean, retry):
            return retry
        print(f"Dosage guard triggered (falling back to verified original): src={extract_numbers(clean)} out={extract_numbers(out)}", flush=True)
        return clean
    except Exception as e:
        print("Translation skipped:", e, flush=True)
        return clean

async def localize_advisory(answer: str, target_lang: str, state: str = "", weather: str | None = None) -> tuple[str, str | None]:
    loc_ans = await _translate(answer, target_lang, state=state, strict_numbers=True)
    loc_w = await _translate(weather, target_lang, strict_numbers=False) if weather else None
    return loc_ans, loc_w

async def to_english_query(query: str) -> str:
    prompt = (
        "Translate or normalize this Indian farmer's crop query into a short, literal English search query "
        "(crop name + pest, disease, or issue). If it is already clear English, return it unchanged. "
        "Do NOT add treatments or extra explanation. Output ONLY the English query.\n\n"
        f"Query: {query}"
    )
    try:
        out = await _call_ollama(prompt)
        return out.splitlines()[0].strip().strip('"\'') if out else query
    except Exception as e:
        print("Query pivot skipped:", e, flush=True)
        return query
