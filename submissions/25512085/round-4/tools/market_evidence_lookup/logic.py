import json
import os

PATH = 'market_input/market-evidence.json'

def _matches(value, household, sku):
    if not isinstance(value, dict):
        return False
    text = json.dumps(value, ensure_ascii=False).lower()
    return (not household or household in text) and (not sku or sku in text)

def _walk(value, household, sku, found):
    if isinstance(value, dict):
        if _matches(value, household, sku):
            found.append(value)
        for child in value.values():
            _walk(child, household, sku, found)
    elif isinstance(value, list):
        for child in value:
            _walk(child, household, sku, found)

def run(args, kit):
    household = str(args.get('household') or '').strip()
    sku = str(args.get('sku') or '').strip()
    limit = args.get('limit', 10)
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1 or limit > 50:
        return {'ok': False, 'error': 'limit은 1~50 정수여야 합니다.'}
    if not household and not sku:
        return {'ok': False, 'error': 'household 또는 sku 중 하나가 필요합니다.'}
    if not os.path.isfile(PATH):
        return {'ok': True, 'available': False, 'evidence': []}
    try:
        with open(PATH, 'r', encoding='utf-8-sig') as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {'ok': False, 'error': '근거 파일을 읽을 수 없습니다.'}
    found = []
    _walk(data, household.lower(), sku.lower(), found)
    unique = []
    seen = set()
    for row in found:
        marker = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        if marker not in seen:
            seen.add(marker)
            unique.append(row)
    return {'ok': True, 'available': True, 'query': {'household': household or None, 'sku': sku or None}, 'evidence': unique[:limit]}
