#!/usr/bin/env python
import json
import hashlib
import sys
sys.path.insert(0, '.')
from src import embed_client
from src.embed_client import _key

new_queries = {
    'Marathi': 'गव्हाच्या पानांवर पिवळे डाग पडले आहेत, उपाय काय?',
    'Bengali': 'ধানের পাতায় হলুদ দাগ ও পোকার আক্রমণের প্রতিকার কী?',
    'Telugu': 'వరి పంటలో ఆకు ముడత మరియు పురుగు నివారణకు ఏమి చేయాలి?',
    'Kannada': 'ಭತ್ತದ ಬೆಳೆಯಲಿನಲ್ಲಿ ಎಲೆ ಒಣಗುವ ರೋಗಕ್ಕೆ ಪರಿಹಾರವೇನು?',
}

cache = embed_client.load_query_cache()
print(f'Existing cache entries: {len(cache)}')

for lang, query in new_queries.items():
    h = _key(query)
    if h in cache:
        print(f'{lang}: Already in cache')
        continue
    print(f'{lang}: Embedding...')
    vec = embed_client.embed_queries([query], offline=False)
    cache[h] = {"text": query, "vec": vec[0].tolist()}
    print(f'  -> Cached with key {h[:8]}...')

embed_client.config.QUERY_CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
print(f'Total cache entries after: {len(cache)}')