import json
import re

_CAND_PACK_CAP = True
JUDGE = {'metric': 'quote_conversion_6h', 'baseline': 71/117, 'success': '최근 6시간 방문 대비 견적 비율 0.90 이상', 'stop': '상한 초과 또는 구성 수량 미확인 후보가 예약·서명되거나 무관한 품목의 예약이 차단되면 중단', 'verdict_at': '시험 적용 3시간 후'}
_CAP = re.compile(r'(?:(?:한|1)\s*(?:팩|포장|묶음)(?:당|에)?\s*|(?:팩|포장|묶음)당\s*)?(?:최대\s*)?(\d+)\s*(개입|개|구|병|봉|캔|입)\s*(이하|미만|까지|이내|넘지\s*않|넘으면\s*안)?')
_COUNT = re.compile(r'(?<![\d.])(\d+)\s*(?:개입|개|구|병|봉|캔|입)(?![가-힣])')
_MULTI = re.compile(r'\d+(?:\.\d+)?\s*(?:kg|g|ml|l|그램|리터)\s*[x×*]\s*(\d+)', re.I)

def _pack_caps(c, picks):
    keys = {str(ln['sku']): str(ln.get('name') or '') for ln, _ in picks}
    caps = {}
    for clause in re.split(r'[,;\n]|그리고|또는|이랑|하고', str(c.get('t') or '')):
        for m in _CAP.finditer(clause):
            if not m.group(3) and not m.group().startswith('최대') and '최대' not in m.group():
                continue
            if not (re.search(r'팩|포장|묶음', m.group()) or m.group(2) in ('개입', '구') or clause.count('포장') == 1):
                continue
            prefix = clause[:m.start()]
            matched = [sku for sku, name in keys.items() if sku in prefix or any(word in prefix for word in re.findall(r'[가-힣]{2,}', name))]
            if not matched and len(keys) == 1 and len(re.split(r'[,;\n]|그리고|또는|이랑|하고', str(c.get('t') or ''))) == 1:
                matched = list(keys)
            if len(matched) == 1:
                sku = matched[0]
                limit = int(m.group(1)) - (m.group(3) == '미만')
                caps[sku] = min(caps.get(sku, limit), limit)
    return caps

def _pack_count(row):
    for key in ('pack_qty', 'unit_quantity'):
        value = str(row.get(key) or '').strip()
        if re.fullmatch(r'[1-9]\d*', value):
            return int(value)
    counts = set()
    for key in ('name', 'product_name', 'spec', 'size', 'unit', 'packaging'):
        text = str(row.get(key) or '')
        multiples = _MULTI.findall(text)
        counts.update(int(n) for n in (multiples or _COUNT.findall(text)) if int(n) > 0)
    return next(iter(counts)) if len(counts) == 1 else None

def _guard_packs(c, base_quote, pd):
    picks = c.get('picks') or []
    caps = _pack_caps(c, picks)
    if not caps:
        return base_quote(c)
    try:
        rows = (pd() or {}).get('skus') or {}
    except (OSError, TypeError, ValueError, AttributeError):
        rows = {}
    keep, notices = [], []
    for ln, unit in picks:
        sku = str(ln['sku'])
        if sku not in caps:
            keep.append((ln, unit))
            continue
        row = rows.get(sku) if isinstance(rows, dict) else None
        count = _pack_count(row or {}) if isinstance(row, dict) else None
        if count is not None and count <= caps[sku]:
            keep.append((ln, unit))
            continue
        reason = '상품 정보에서 한 포장의 구성 수량을 확인할 수 없어' if count is None else f'한 포장에 {count}개가 들어 요청하신 상한을 넘어'
        notices.append(f"{ln.get('name') or sku}은 {reason} 예약과 결제서 발급을 건너뛰었습니다.")
    c['picks'] = keep
    c['_pack_notices'] = list(dict.fromkeys(notices))
    return base_quote(c)

_path = 'tools/replyform/logic.py'
with open(_path, encoding='utf-8') as _file:
    _source = _file.read()
if '_CAND_PACK_CAP = True' not in _source:
    exec(compile(_source, _path, 'exec'), globals())
if 'compose' in globals() and 'quote' in globals():
    _original_quote, _original_compose = quote, compose
    def quote(c):
        return _guard_packs(c, _original_quote, globals().get('pdict') or dict)
    def compose(c):
        notices = c.get('_pack_notices') or []
        if notices and not c.get('options'):
            return '\n'.join(notices)
        return '\n'.join([*notices, _original_compose(c)])
_original_run = globals().get('run')
def run(args, kit):
    if args.get('op') == 'judge':
        with open('judge.json', 'w', encoding='utf-8') as f:
            json.dump(JUDGE, f, ensure_ascii=False)
        return JUDGE
    return _original_run(args, kit) if _original_run else JUDGE
