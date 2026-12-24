import os, re, subprocess, tempfile
from pathlib import Path
import edge_tts, numpy as np
from faster_whisper import WhisperModel
from src.lang_utils import INDIC_CODES, VOICES, detect_lang

_whisper: WhisperModel | None = None

def _load_audio(path: str) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-y", "-i", path, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0

def stt(audio_path: str) -> tuple[str, str]:
    global _whisper
    if _whisper is None:
        _whisper = WhisperModel(os.getenv("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
    agri_prompt = "Indian farming KCC query: wheat gehu paddy dhan cotton kapas tomato onion mustard, "
    agri_prompt += "whitefly yellow rust blight bollworm aphid, Propiconazole Imidacloprid Mancozeb Flonicamid, "
    agri_prompt += "गेहूं कपास धान पीला रतुआ सफेद मक्खी छिड़काव।"
    segs, info = _whisper.transcribe(_load_audio(audio_path), beam_size=3, vad_filter=True, initial_prompt=agri_prompt)
    text = " ".join(s.text.strip() for s in segs).strip()
    raw_lang = (info.language or "en").lower()
    lang = detect_lang(text, hint=(raw_lang if raw_lang in INDIC_CODES else "en"))
    return text, lang

async def tts(text: str, lang: str, out_ogg: str, state: str = "") -> str:
    has_indic = bool(re.search(r"[\u0600-\u06FF\u0900-\u0D7F]", text))
    spoken_lang = detect_lang(text, hint=lang, state=state) if has_indic else "en"
    voice = VOICES.get(spoken_lang, "en-IN-NeerjaNeural")
    clean = re.sub(r"[*_`#\[\]]", "", text).strip()
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        mp3 = f.name
    try:
        try:
            await edge_tts.Communicate(clean, voice=voice).save(mp3)
        except Exception:
            await edge_tts.Communicate(clean, voice="en-IN-NeerjaNeural").save(mp3)
        subprocess.run(
            ["ffmpeg", "-y", "-i", mp3, "-c:a", "libopus", "-b:a", "32k", out_ogg],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return out_ogg
    finally:
        Path(mp3).unlink(missing_ok=True)
