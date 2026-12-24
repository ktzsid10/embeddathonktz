import pytest
from src.lang_utils import detect_lang
from src.safety_guard import get_cautions, pick_safe_hit
from src.translator import verify_dosage_integrity

@pytest.mark.parametrize("chem", [
    "Dichlorvos 76% EC", "Nuvan 2 ml/L", "Paraquat 24% SL", "Gramoxone",
    "Phorate 10G", "Endosulfan", "Triazophos", "Methomyl", "Dicofol", "डाईक्लोरवास",
])
def test_banned_chemicals_blocked(chem):
    hit, reason = pick_safe_hit("pest in cotton", [{"crop": "Cotton", "answer": f"Spray {chem} 200 ml/acre"}])
    assert hit is None and reason == "banned_pesticide_filtered"

def test_banned_skipped_for_safe_second_hit():
    hits = [
        {"crop": "Cotton", "answer": "Spray Dichlorvos 200 ml/acre"},
        {"crop": "Cotton", "answer": "Spray Flonicamid 50% WG 80 gm/acre"},
    ]
    hit, reason = pick_safe_hit("whitefly in cotton", hits)
    assert reason is None and "Flonicamid" in hit["answer"]

@pytest.mark.parametrize("query,crop,ans,expected", [
    ("fungus in guava", "Guava", "Spray Mancozeb 2 gm/L", "mancozeb_restricted_crop"),
    ("pest in tomato", "Tomato", "Spray Rogor 250 ml/acre", "dimethoate_banned_raw_produce"),
    ("pest in okra", "Okra", "Spray Monocrotophos 2 ml/L", "monocrotophos_banned_on_vegetables"),
    ("pest in citrus", "Citrus", "Spray Chlorpyriphos 2 ml/L", "chlorpyriphos_restricted_crop"),
    ("weed in potato", "Potato", "Spray Oxyfluorfen 100 ml/acre", "oxyfluorfen_restricted_crop"),
])
def test_crop_specific_restrictions(query, crop, ans, expected):
    hit, reason = pick_safe_hit(query, [{"crop": crop, "answer": ans}])
    assert hit is None and reason == expected

def test_crop_mismatch_multilingual():
    hit, reason = pick_safe_hit("गेहूं में पीला रतुआ रोग", [{"crop": "Green Gram (Moong)", "answer": "Spray Mancozeb"}])
    assert hit is None and reason.startswith("crop_mismatch")

def test_cautions_attached():
    assert get_cautions("Apply Glyphosate 41% SL 1 L/acre")
    assert get_cautions("Use Carbofuran 3% CG 10 kg/acre")
    assert not get_cautions("Spray Propiconazole 25% EC 200 ml/acre")

def test_dosage_integrity_cross_script():
    assert verify_dosage_integrity("Spray 200 ml + 100 gm in 200 L", "২০০ লিটার পানিতে ২০০ মিলি + ১০০ গ্রাম স্প্রে করুন")
    assert verify_dosage_integrity("Propiconazole 25% EC 200 ml", "प्रोपिकोनाजोल 25% EC 200 मिली")
    assert not verify_dosage_integrity("Spray 200 ml/acre", "২০০০ মিলি প্রতি একরে স্প্রে করুন")
    assert not verify_dosage_integrity("Spray 0.5 ml/L", "5 ml/L spray karein")

@pytest.mark.parametrize("text,expected", [
    ("gehu me pila ratua", "hi"),
    ("kapas mein safed makkhi ke liye kya dalen", "hi"),
    ("kapus fawarni sathi dawai", "mr"),
    ("whitefly control in cotton", "en"),
    ("గోధుమలో పసుపు తుప్పు", "te"),
    ("তুলা গাছে সাদা মাছি দমন", "bn"),
])
def test_code_mix_and_indic_detection(text, expected):
    assert detect_lang(text) == expected
