# Failure Cases (test + crosslingual + oob_test split — confident but wrong)

Manual audit of the top-5 highest-scoring mismatches flagged by the crop+category relevance proxy. Three of the five (#1, #3, #4) are semantically accurate retrievals penalized by noisy KCC labels, one (#2) is a data-preprocessing artifact (HTML entities), and one (#5) is a real safety failure caused by an underspecified query.

## 1. score 0.998 (threshold 0.05, margin 0.053)
- Query: fertiliser dose of sugarcane
- Expected: crop='Sunnhemp (Patua)', category='0'
- Retrieved: fertilizer dose of sugarcane  [crop='Sugarcane (Noble Cane)', category='Sugar and Starch Crops']
- Retrieved answer: urea 50 kilo,single super phosphate 50 kilo/acre
- Top-2: crop='Sugarcane (Noble Cane)', cat='Sugar and Starch Crops' (score 0.945)
- Top-3: crop='Sugarcane (Noble Cane)', cat='Sugar and Starch Crops' (score 0.920)
- Cause: **Ground-truth label noise in KCC.** The query explicitly asks for sugarcane fertiliser dosage and the retriever returned the exact sugarcane advisory; the KCC call record was mis-logged under `Sunnhemp (Patua)` with `category='0'`.

## 2. score 0.976 (threshold 0.05, margin 0.025)
- Query: &#2360;&#2350;&#2352; &#2360;&#2381;&#2325;&#2370;&#2351;&#2360;&#2375; &#2350;&#2375; &#2347;&#2370;&#2354; &#2327;&#2367;&#2352; &#2352;&#2361;&#2375; &#2361;&#2376; ?
- Expected: crop='Summer Squash (Vegetable Marrow)', category='Vegetables'
- Retrieved: &#2350;&#2325;&#2381;&#2325;&#2366; &#2325;&#2368; &#2313;&#2344;&#2381;&#2344;&#2340; &#2325;&#2367;&#2360;&#2381;&#2350; &#2325;&#2379;&#2344; &#2360;&#2375; &#2361;&#2376; ?  [crop='Maize (Makka)', category='Millets']
- Retrieved answer: &#2350;&#2325;&#2381;&#2325;&#2366; &#2325;&#2368; &#2313;&#2344;&#2381;&#2344;&#2340; &#2325;&#2367;&#2360;&#2381;&#2350; &#2325;&#2379;&#2344; : &#2309;&#2352;&#2381;&#2354;&#2368; &#2325;&#2350;&#2
- Top-2: crop='Apple', cat='Fruits' (score 0.951)
- Top-3: crop='Others', cat='Others' (score 0.898)
- Cause: **Unescaped HTML character entities in raw KCC text.** Both strings are HTML-encoded Devanagari ("समर स्कूयसे मे फूल गिर रहे है ?" vs. "मक्का की उन्नत किस्म कोन से है ?"). Because `html.unescape()` was not applied during `data_prep`, embeddings latched onto shared `&#23..;` entity patterns rather than crop semantics. Note: its margin (`0.025`) falls below `0.05`, so the active abstention policy catches and escalates this case at runtime.

## 3. score 0.970 (threshold 0.05, margin 0.070)
- Query: Information about weather forecost of District - Bareilly in Block -Nawabganj..?
- Expected: crop='Paddy (Dhan)', category='Cereals'
- Retrieved: Information about of weather forecast of Block Nawabganj in District Bareilly ?  [crop='Others', category='Others']
- Retrieved answer: मौसम का पूर्वानुमान संभावना है अगले पांच दिनों में मध्यम से वर्षा लेकिन आंशिक रूप से बादल छाए रहेंगे। आज की अपेक्षा अधिकतम तापमान 31°C और न्यूनतम तापमान 26°C है हवा की गति 7 से 11 किलोमीटर प्रति घंटा
- Top-2: crop='Others', cat='Others' (score 0.900)
- Top-3: crop='Others', cat='Others' (score 0.894)
- Cause: **Proxy-label mismatch on crop-agnostic queries.** Retrieval matched the exact same district and block weather forecast (and surfaced a Hindi weather advisory for an English query), but KCC inconsistently tags weather calls under either the caller's crop (`Paddy (Dhan)`) or `Others`.

## 4. score 0.967 (threshold 0.05, margin 0.065)
- Query: Information regarding poultry farming?
- Expected: crop='Goose', category='Avian'
- Retrieved: information in poultry farm ?  [crop='POULTRY FARM', category='Animal']
- Retrieved answer: please contact your veterinary doctors
- Top-2: crop='2825', cat='Avian' (score 0.902)
- Top-3: crop='Others', cat='Others' (score 0.899)
- Cause: **Inconsistent KCC taxonomy.** Retrieval is semantically exact, but KCC fragments poultry records across overlapping labels (`Goose/Avian`, `POULTRY FARM/Animal`, and numeric noise like `crop='2825'`).

## 5. score 0.964 (threshold 0.05, margin 0.079)
- Query: asked for plant protection
- Expected: crop='Others', category='Others'
- Retrieved: Asked about plant protection in  [crop='Tomato', category='Vegetables']
- Retrieved answer: spray 2.0 g. Metalaxyl - MZ 72WP.
- Top-2: crop='Paddy (Dhan)', cat='Cereals' (score 0.885)
- Top-3: crop='Bengal Gram (Gram/Chick Pea/Kabuli/Chana)', cat='Pulses' (score 0.847)
- Cause: **Genuine safety failure on an underspecified query.** The KCC call log omitted both crop and pest, yet matched a truncated template (`"Asked about plant protection in"`) with high score and margin (`0.079`), surfacing a Tomato-specific fungicide dosage. Production deployment needs a minimum specificity/crop-presence check before recommending chemical advisories.
