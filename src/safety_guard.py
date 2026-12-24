import re, httpx

# CIBRC/PPQS outright banned, export-only, withdrawn, refused & phased-out formulations (updated Oct 2026)
BANNED_RE = re.compile(
    r"\b("
    r"alachlor|aldicarb|aldrin|benomyl|benzene\s*hexachloride|bhc|calcium\s*cyanide|carbaryl|"
    r"chlorbenzilate|chlordane|chlorfenvinphos|copper\s*acetoarsenite|diazinon|dbcp|dibromochloropropane|"
    r"dichlorvos|ddvp|nuvan|dicofol|dieldrin|dinocap|endosulfan|endrin|ethyl\s*mercury|ethyl\s*parathion|"
    r"ethylene\s*dibromide|edb|fenarimol|fenthion|heptachlor|lindane|gamma[\s\-]*hch|linuron|"
    r"maleic\s*hydrazide|menazon|methomyl|methoxy\s*ethyl\s*mercury|methyl\s*parathion|metoxuron|"
    r"nitrofen|paraquat|gramoxone|pcnb|pentachloronitrobenzene|pentachlorophenol|phenyl\s*mercury|"
    r"phorate|thimet|phosphamidon|dimecron|sodium\s*cyanide|sodium\s*methane\s*arsonate|tetradifon|"
    r"thiometon|toxaphene|camphechlor|triazophos|tridemorph|trichloro\s*acetic\s*acid|trichlorfon|"
    r"nicotine\s*sulphate|nicotine\s*sulfate|dalapon|ferbam|formothion|nickel\s*chloride|"
    r"paradichlorobenzene|pdcb|simazine|sirmate|warfarin|ddt|fenitrothion|"
    r"2,4,5[\-\s]*t|ammonium\s*sulphamate|azinphos|binapacryl|calcium\s*arsenate|carbophenothion|"
    r"chinomethionate|dicrotophos|epn|fentin|lead\s*arsenate|leptophos|mephosfolan|mevinphos|"
    r"disulfoton|vamidothion|"
    r"monocrotophos\s*36\s*%?\s*sl|carbofuran\s*50\s*%?\s*sp|"
    r"डाईक्लोरवास|डाइक्लोरवोस|नुवान|फोरेट|थिमेट|पैराक्वाट|एंडोसल्फान|ट्रायजोफॉस|मेथोमिल|डाइकोफॉल"
    r")\b", re.I,
)

# Crop-specific CIBRC prohibitions (S.O. 4294(E) & earlier orders)
CROP_RESTRICTIONS = [
    (r"\b(chlorpyriphos|chlorpyrifos|क्लोरोपायरीफॉस)\b", r"\b(ber|citrus|orange|lemon|kinnow|lime|mosambi|tobacco|नींबू|संतरा|बेर|तंबाकू)\b", "chlorpyriphos_restricted_crop"),
    (r"\b(mancozeb|dithane|m[\-\s]*45|एम[\-\s]*45|एम[\-\s]*४५|मैंकोजेब)\b", r"\b(guava|amrood|अमरूद|jowar|sorghum|ज्वार|tapioca|cassava)\b", "mancozeb_restricted_crop"),
    (r"\b(monocrotophos|मोनोक्रोटोफॉस)\b", r"\b(tomato|potato|onion|brinjal|okra|bhindi|cauliflower|cabbage|chilli|mirch|pea|radish|cucumber|vegetable|सब्जी|टमाटर|आलू|प्याज|बैंगन|भिंडी|गोभी|मिर्च)\b", "monocrotophos_banned_on_vegetables"),
    (r"\b(oxyfluorfen|ऑक्सीफ्लोरफेन)\b", r"\b(potato|aalu|आलू|groundnut|peanut|मूंगफली)\b", "oxyfluorfen_restricted_crop"),
    (r"\b(quinalphos|क्विनालफॉस)\b", r"\b(jute|जूट|cardamom|इलायची|sorghum|jowar|ज्वार)\b", "quinalphos_restricted_crop"),
    (r"\b(malathion|मैलाथियान)\b", r"\b(sorghum|jowar|pea|matar|soybean|castor|sunflower|okra|bhindi|brinjal|baingan|cauliflower|radish|turnip|tomato|apple|mango|grape|ज्वार|मटर|सोयाबीन|भिंडी|बैंगन|गोभी|मूली|टमाटर|सेब|आम|अंगूर)\b", "malathion_restricted_crop"),
    (r"\b(dimethoate|rogor|रोगोर|डाइमेथोएट)\b", r"\b(tomato|cucumber|radish|carrot|onion|apple|grape|guava|ber|mango|papaya|pomegranate|chilli|coriander|cabbage|टमाटर|खीरा|मूली|गाजर|प्याज|सेब|अंगूर|अमरूद|आम)\b", "dimethoate_banned_raw_produce"),
    (r"\b(dazomet)\b", r"\b(tea|चाय)\b", "dazomet_banned_on_tea"),
]

# Legal-but-restricted substances requiring mandatory operator/formulation notices
CAUTION_RULES = [
    (r"\b(glyphosate|roundup|ग्लाइफोसेट)\b", "Caution: Glyphosate may only be applied through licensed Pest Control Operators (CIBRC 2022 order)."),
    (r"\b(aluminium\s*phosphide|aluminum\s*phosphide|celphos|methyl\s*bromide)\b", "Caution: Restricted fumigant — must only be handled by government-approved Pest Control Operators."),
    (r"\b(carbofuran|furadan|कार्बोफ्यूरान)\b", "Caution: Only Carbofuran 3% CG (encapsulated granule) formulation is permitted; all other formulations are banned."),
    (r"\b(captafol)\b", "Caution: Captafol foliar spray is banned; permitted only for seed treatment."),
]

SPRAY_RE = re.compile(r"\b(spray|फवारणी|छिड़काव|স্প্রে|చల్లండి|ml|gm|gram|ग्रॅम|मिली|लिटर|लीटर|lit|acre|ekar|एकड़|fungicide|insecticide|ec|wp|wg|sl)\b", re.I)

CROP_PATTERNS = {
    "wheat": r"(wheat|gehu|gehun|गेहूं|गेहूँ|गहू|গম|గోధుమ|கோதுமை|ઘઉં|ਕਣਕ|ଗହମ|ಗೋಧಿ)",
    "paddy": r"(paddy|rice|dhan|dhaan|धान|भात|ধান|వరి|நெல்|ડાંગર|ਝੋਨਾ|ଧାନ|ಭತ್ತ|നെല്ല്)",
    "cotton": r"(cotton|kapas|kapaas|कपास|कापूस|তুলা|పత్తి|பருத்தி|કપાસ|ਨਰਮਾ|କପା|ಹತ್ತಿ)",
    "tomato": r"(tomato|tamatar|टमाटर|टोमॅटो|টমেটো|టమోటా|தக்காளி|ટામેટા|ਟਮਾਟਰ|ଟମାଟୋ|ಟೊಮೇಟೊ)",
    "potato": r"(potato|aalu|alu|आलू|बटाटा|আলু|బంగాళాదుంప|உருளைக்கிழங்கு|બટાકા|ਆਲੂ|ଆଳୁ|ಆಲೂಗಡ್ಡೆ)",
    "onion": r"(onion|pyaj|pyaz|kanda|प्याज|कांदा|পেঁয়াজ|ఉల్లి|வெங்காயம்|ડુંગળી|ਪਿਆਜ਼|ପିଆଜ|ಈರುಳ್ಳಿ)",
    "mustard": r"(mustard|sarson|sarso|सरसों|मोहरी|সরিষা|ఆవాలు|கடுகு|રાયડો|ਸਰ੍ਹੋਂ|ସୋରିଷ|ಸಾಸಿವೆ)",
    "maize": r"(maize|corn|makka|मक्का|मका|ভুট্টা|మొక్కజొన్న|மக்காச்சோளம்|મકાઈ|ਮੱਕੀ|ମକା|ಮೆಕ್ಕೆಜೋಳ)",
    "gram": r"(chickpea|chana|चना|हरभरा|ছোলা|శనగ|கொண்டைக்கடலை|ચણા|ਛੋਲੇ|ବୁଟ|ಕಡಲೆ)",
    "soybean": r"(soybean|soya|सोयाबीन|সয়াবিন|సోయాబీన్|சோயா|સોયાબીન|ସୋୟାବିନ|ಸೋಯಾಬೀನ್)",
    "chilli": r"(chilli|chili|mirch|mirchi|मिर्च|मिरची|মরিচ|మిరప|மிளகாய்|મરચાં|ମରିଚ|ಮೆಣಸಿನಕಾಯಿ)",
    "brinjal": r"(brinjal|eggplant|baingan|बैंगन|वांगी|বেগুন|వంకాయ|கத்திரிக்காய்|રીંગણ|ବାଇଗଣ|ಬದನೆಕಾಯಿ)",
    "okra": r"(okra|bhindi|lady\s*finger|भिंडी|भेंडी|ঢেঁড়স|బెండ|வெண்டைக்காய்|ભીંડા|ଭେଣ୍ଡି|ಬೆಂಡೆಕಾಯಿ)",
    "sugarcane": r"(sugarcane|ganna|गन्ना|ऊस|আখ|చెరకు|கரும்பு|શેરડી|ଆଖୁ|ಕಬ್ಬು)",
    "groundnut": r"(groundnut|peanut|moongfali|mungfali|मूंगफली|भुईमूग|চিনাবাদাম|వేరుశనగ|நிலக்கடலை|ମଗଫଳି|ಶೇಂಗಾ)",
}

def get_cautions(answer: str) -> list[str]:
    return [msg for pat, msg in CAUTION_RULES if re.search(pat, answer, re.I)]

def _check_restrictions(crop_ctx: str, answer: str) -> str | None:
    if re.search(r"\btrifluralin\b", answer, re.I) and not re.search(CROP_PATTERNS["wheat"], crop_ctx, re.I):
        return "trifluralin_wheat_only"
    for chem_pat, crop_pat, code in CROP_RESTRICTIONS:
        if re.search(chem_pat, answer, re.I) and re.search(crop_pat, crop_ctx, re.I):
            return code
    return None

def pick_safe_hit(query: str, hits: list[dict]) -> tuple[dict | None, str | None]:
    wanted = [c for c, pat in CROP_PATTERNS.items() if re.search(pat, query, re.I)]
    reason = None
    for h in hits:
        ans = h.get("answer", "")
        if BANNED_RE.search(ans):
            reason = "banned_pesticide_filtered"
            continue
        if wanted and not any(re.search(CROP_PATTERNS[c], h.get("crop", ""), re.I) for c in wanted):
            reason = f"crop_mismatch(wanted={wanted[0]},got={h.get('crop')})"
            continue
        restr = _check_restrictions(f"{query} {h.get('crop', '')}", ans)
        if restr:
            reason = restr
            continue
        return h, None
    return None, reason or "no_safe_hit"

async def spray_weather(lat: float, lon: float) -> str | None:
    url = "https://api.open-meteo.com/v1/forecast"
    params = {"latitude": lat, "longitude": lon, "hourly": "precipitation_probability,precipitation,wind_speed_10m", "forecast_hours": 12, "timezone": "Asia/Kolkata"}
    try:
        async with httpx.AsyncClient(timeout=8.0) as c:
            h = (await c.get(url, params=params)).json().get("hourly", {})
    except Exception:
        return None
    prob = max(h.get("precipitation_probability", [0])[:12])
    rain = round(sum(h.get("precipitation", [0.0])[:12]), 1)
    wind = round(max(h.get("wind_speed_10m", [0.0])[:12]), 1)
    if prob >= 50 or rain >= 1.5:
        return f"Weather Alert: Rain likely in next 12h ({prob}%, {rain} mm) — delay spraying."
    if wind >= 15.0:
        return f"Weather Alert: High wind ({wind} km/h) — delay spraying to avoid drift."
    return f"Weather OK for spraying (rain {prob}%, wind {wind} km/h)."
