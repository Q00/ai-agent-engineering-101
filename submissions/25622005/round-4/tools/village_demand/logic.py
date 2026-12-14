import json, os, time, re
import httpx

def _load_json(path, default):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def _save_json(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))

KEYWORDS = [
    '우유', '계란', '달걀', '쌀', '채소', '야채', '과일', '두부', '세탁세제', '세제',
    '커피', '차', '빵', '국수', '라면', '요거트', '견과류', '생선', '고기', '반찬',
    '기저귀', '칫솔', '청소', '휴지', '담배', '셔틀콕', '장갑', '노트북', '휴대전화',
    '냉장고', '밥솥', '올리브유', '파스타', '양념', '간식', '단백질', '초밥', '돈카츠'
]

def run(args, kit):
    now = int(time.time())
    if kit.testing:
        v = {
            'day': 1, 'weekday': '목요일', 'part': '아침', 'weather': '비',
            'market_day': False, 'payday': False, 'households': 500, 'wanting_to_come': 52,
            'in_town': [
                {'name': '테스트-0001', 'lives_in': '아랫마을', 'thinking': '우유랑 계란이 떨어졌고 세탁세제도 필요해요.'}
            ]
        }
        cat = [
            {'sku': 'G001', 'name': '서울우유 1L', 'category': '식품>유제품>우유', 'price': 3000},
            {'sku': 'G002', 'name': '유정란 10구', 'category': '식품>계란', 'price': 4500}
        ]
    else:
        r = httpx.get(f'{kit.market}/api/village', timeout=15)
        r.raise_for_status()
        v = r.json()
        cat = []
        try:
            rc = httpx.get(f'{kit.market}/api/catalog', timeout=15)
            if rc.status_code == 200:
                d = rc.json()
                cat = d if isinstance(d, list) else d.get('items', d.get('catalog', []))
        except Exception:
            pass

    in_town = v.get('in_town') or []
    snap = {
        'ts': now,
        'day': v.get('day'),
        'weekday': v.get('weekday'),
        'part': v.get('part'),
        'weather': v.get('weather'),
        'market_day': bool(v.get('market_day')),
        'payday': bool(v.get('payday')),
        'wanting_to_come': int(v.get('wanting_to_come') or 0),
        'in_town_count': len(in_town),
    }
    hist = _load_json('village_history.json', [])
    if not isinstance(hist, list):
        hist = []
    hist.append(snap)
    hist = hist[-120:]
    _save_json('village_history.json', hist)

    thinking_map = _load_json('village_thinking.json', {})
    if not isinstance(thinking_map, dict):
        thinking_map = {}
    kw_counts = {}
    for p in in_town:
        name = (p.get('name') or '').strip()
        th = (p.get('thinking') or '').strip()
        if name and th:
            thinking_map[name] = {'thinking': th, 'lives_in': p.get('lives_in', ''), 'ts': now}
        if th:
            for kw in KEYWORDS:
                if kw in th:
                    kw_counts[kw] = kw_counts.get(kw, 0) + 1
    # keep recent 400 residents
    if len(thinking_map) > 400:
        items = sorted(thinking_map.items(), key=lambda x: x[1].get('ts', 0), reverse=True)[:400]
        thinking_map = dict(items)
    _save_json('village_thinking.json', thinking_map)

    sku_scores = {}
    for item in cat:
        sku = item.get('sku')
        if not sku:
            continue
        text = f"{item.get('name', '')} {item.get('category', '')}"
        score = 0
        matched = []
        for kw, cnt in kw_counts.items():
            if kw in text:
                score += cnt
                matched.append(kw)
        if score > 0:
            sku_scores[sku] = {'score': score, 'matched': matched, 'name': item.get('name', ''), 'cost': item.get('price', 0)}

    top_skus = sorted(sku_scores.items(), key=lambda x: x[1]['score'], reverse=True)[:30]
    demand = {
        'updated': now,
        'snap': snap,
        'top_keywords': sorted(kw_counts.items(), key=lambda x: x[1], reverse=True)[:15],
        'sku_scores': {k: v['score'] for k, v in top_skus},
        'top_skus': [{'sku': k, **v} for k, v in top_skus[:15]],
    }
    _save_json('village_demand.json', demand)
    return {
        'snap': snap,
        'history_len': len(hist),
        'thinking_saved': len(thinking_map),
        'top_keywords': demand['top_keywords'][:10],
        'top_skus': demand['top_skus'][:10],
    }
