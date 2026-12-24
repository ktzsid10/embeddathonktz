import re

INDIC_CODES = {"hi", "mr", "bn", "te", "ta", "gu", "kn", "ml", "pa", "or", "ur", "en"}
SCRIPT_RANGES = [
    ("bn", r"[\u0980-\u09FF]"), ("pa", r"[\u0A00-\u0A7F]"),
    ("gu", r"[\u0A80-\u0AFF]"), ("or", r"[\u0B00-\u0B7F]"),
    ("ta", r"[\u0B80-\u0BFF]"), ("te", r"[\u0C00-\u0C7F]"),
    ("kn", r"[\u0C80-\u0CFF]"), ("ml", r"[\u0D00-\u0D7F]"),
    ("ur", r"[\u0600-\u06FF]"),
]
MARATHI_RE = re.compile(r"(ळ|करावी|फवारणी|पाण्यामध्ये|आहे|कांदा|ग्रॅम|कापूस|गहू)")
MARATHI_LATIN_RE = re.compile(r"\b(fawarni|favarni|kapus|gahu|karavi|panyamadhe|ahe|sathi|kanda)\b", re.I)
HINGLISH_AGRI_RE = re.compile(
    r"\b(gehu|gehun|kapas|kapaas|dhan|dhaan|ratua|keeda|kida|dawai|dawa|chhidkav|fasal|"
    r"tamatar|aalu|alu|pyaj|pyaz|sarson|sarso|makka|chana|bhindi|baingan|ganna|moongfali|"
    r"safed|makkhi|pila|peela|patta|patte|rog|bimari|khad|kheti)\b", re.I
)
HINGLISH_GRAMMAR_RE = re.compile(
    r"\b(me|mein|ke|liye|kya|kaise|hai|ho|raha|rahi|karna|karein|kare|dalen|dale|lag|gaya|gayi|batao|bataiye|ka|ki|ko)\b", re.I
)

VOICES = {
    "en": "en-IN-NeerjaNeural", "hi": "hi-IN-SwaraNeural",
    "mr": "mr-IN-AarohiNeural", "bn": "bn-IN-TanishaaNeural",
    "ta": "ta-IN-PallaviNeural", "te": "te-IN-ShrutiNeural",
    "gu": "gu-IN-DhwaniNeural", "kn": "kn-IN-SapnaNeural",
    "ml": "ml-IN-SobhanaNeural", "ur": "ur-IN-GulNeural",
    "pa": "hi-IN-SwaraNeural",   "or": "hi-IN-SwaraNeural",
}

ABSTAIN_MSG = {
    "hi": "इस सवाल पर सुरक्षित दवाई बताना संभव नहीं है (Ticket #{tid})। सवाल कृषि विशेषज्ञ को भेज दिया गया है। तुरंत मदद के लिए KCC 1800-180-1551 पर कॉल करें।",
    "mr": "या प्रश्नावर सुरक्षित औषध सांगणे शक्य नाही (Ticket #{tid}). प्रश्न कृषी तज्ञांकडे पाठवला आहे. तात्काळ मदतीसाठी KCC 1800-180-1551 वर कॉल करा.",
    "te": "ఈ ప్రశ్నకు సురక్షితమైన మందు సూచించడం సాధ్యం కాదు (Ticket #{tid}). మీ ప్రశ్నను వ్యవసాయ నిపుణులకు పంపాము. తక్షణ సహాయం కోసం KCC 1800-180-1551 కు కాల్ చేయండి.",
    "ta": "இந்தக் கேள்விக்கு பாதுகாப்பான மருந்து பரிந்துரைக்க முடியாது (Ticket #{tid}). வேளாண் நிபுணருக்கு அனுப்பப்பட்டுள்ளது. உடனடி உதவிக்கு KCC 1800-180-1551 அழைக்கவும்.",
    "bn": "এই প্রশ্নে নিরাপদ ওষুধ বলা সম্ভব নয় (Ticket #{tid})। প্রশ্নটি কৃষি বিশেষজ্ঞের কাছে পাঠানো হয়েছে। জরুরি সাহায্যের জন্য KCC 1800-180-1551-এ কল করুন।",
    "gu": "આ પ્રશ્ન પર સુરક્ષિત દવા જણાવવી શક્ય નથી (Ticket #{tid}). પ્રશ્ન કૃષિ નિષ્ણાતને મોકલવામાં આવ્યો છે. તાત્કાલિક મદદ માટે KCC 1800-180-1551 પર કોલ કરો.",
    "kn": "ಈ ಪ್ರಶ್ನೆಗೆ ಸುರಕ್ಷಿತ ಔಷಧಿ ಸೂಚಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ (Ticket #{tid}). ಕೃಷಿ ತಜ್ಞರಿಗೆ ಕಳುಹಿಸಲಾಗಿದೆ. ತುರ್ತು ಸಹಾಯಕ್ಕಾಗಿ KCC 1800-180-1551 ಗೆ ಕರೆ ಮಾಡಿ.",
    "ml": "ഈ ചോദ്യത്തിന് സുരക്ഷിതമായ മരുന്ന് നിർദ്ദേശിക്കാൻ കഴിയില്ല (Ticket #{tid}). കൃഷി വിദഗ്ധന് അയച്ചിട്ടുണ്ട്. അടിയന്തര സഹായത്തിന് KCC 1800-180-1551 വിളിക്കുക.",
    "pa": "ਇਸ ਸਵਾਲ ਤੇ ਸੁਰੱਖਿਅਤ ਦਵਾਈ ਦੱਸਣੀ ਸੰਭਵ ਨਹੀਂ (Ticket #{tid})। ਸਵਾਲ ਖੇਤੀਬਾੜੀ ਮਾਹਿਰ ਨੂੰ ਭੇਜਿਆ ਗਿਆ ਹੈ। ਤੁਰੰਤ ਮਦਦ ਲਈ KCC 1800-180-1551 ਤੇ ਕਾਲ ਕਰੋ।",
    "or": "ଏହି ପ୍ରଶ୍ନ ପାଇଁ ସୁରକ୍ଷିତ ଔଷଧ କହିବା ସମ୍ଭବ ନୁହେଁ (Ticket #{tid})। ପ୍ରଶ୍ନ କୃଷି ବିଶେଷଜ୍ଞଙ୍କୁ ପଠାଯାଇଛି। ତୁରନ୍ତ ସହାୟତା ପାଇଁ KCC 1800-180-1551 ରେ କଲ୍ କରନ୍ତୁ।",
    "en": "Not confident enough to recommend a safe treatment (Ticket #{tid}). Escalated to an agronomist. For urgent help, call KCC 1800-180-1551.",
}

def detect_lang(text: str, hint: str | None = None, state: str = "") -> str:
    if re.search(r"[\u0900-\u097F]", text):
        if hint == "mr" or "maharashtra" in state.lower() or MARATHI_RE.search(text):
            return "mr"
        return "hi"
    for code, pat in SCRIPT_RANGES:
        if re.search(pat, text):
            return code
    if MARATHI_LATIN_RE.search(text):
        return "mr"
    if HINGLISH_AGRI_RE.search(text) or len(HINGLISH_GRAMMAR_RE.findall(text)) >= 2:
        return "hi"
    return hint if hint in INDIC_CODES else "en"

def abstain_text(lang: str, tid: int) -> str:
    return ABSTAIN_MSG.get(lang, ABSTAIN_MSG["en"]).format(tid=tid)
