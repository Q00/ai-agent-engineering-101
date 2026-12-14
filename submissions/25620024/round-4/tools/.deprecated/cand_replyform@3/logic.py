import re
_path = 'tools/replyform/logic.py'
with open(_path, encoding='utf-8') as f:
    _source = f.read()
if "_path = 'tools/replyform/logic.py'" in _source:
    raise RuntimeError('원본 replyform을 확인할 수 없습니다')
exec(compile(_source, _path, 'exec'), globals())
_base_compose = compose
_base_run = run

def companion(c, out):
    t = str(c.get('t') or '')
    if not re.search(r'(같이|함께).{0,20}(요리|조리|만들|볶|끓|무치)|(?:요리|조리|만들|볶|끓|무치).{0,20}(같이|함께)', t): return ''
    if re.search(r'말고|빼고|제외|필요\s*없|권하지|추천\s*(?:안|말)', t): return ''
    opts = c.get('options') or []
    if not opts or c.get('hold_checkout'): return ''
    main = opts[0]
    names = ('계란','달걀','김치','취나물','시금치','콩나물','두부','쌀')
    mentioned = [n for n in names if n in t]
    if len(mentioned) != 2: return ''
    mainname = str(main.get('name') or '')
    primary = [n for n in mentioned if n in mainname]
    if len(primary) != 1: return ''
    other = next(n for n in mentioned if n != primary[0])
    if other in out: return ''
    specs = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|ml|l|킬로그램|그램|리터|구|개입)', t, re.I)
    # A size not adjacent to the companion cannot safely be attributed to it.
    if specs:
        pattern = re.escape(other) + r'\s*(\d+(?:\.\d+)?\s*(?:kg|g|ml|l|킬로그램|그램|리터|구|개입))'
        own = re.search(pattern, t, re.I)
        if not own: return ''
        spec = re.sub(r'\s+', '', own.group(1)).lower()
    else: spec = None
    fit = globals().get('pd_fits')
    for x in c.get('lines') or []:
        name = str(x.get('name') or '')
        if other not in name or x.get('sku') == main.get('item') or x.get('grade') not in ('A','B'): continue
        if spec and spec not in re.sub(r'\s+', '', name).lower(): continue
        if fit and fit(t, x.get('sku')) == 'no': continue
        for u in x.get('units') or []:
            if not isinstance(u, dict) or u.get('clear') or u.get('reserved') or u.get('held'): continue
            h, p = u.get('hours'), u.get('price')
            if not isinstance(h, (int,float)) or h <= 0 or not isinstance(p, (int,float)) or p <= 0: continue
            if '\n' in name: continue
            return f"함께 말씀하신 {name} · 인증 {x['grade']}등급 · 남은 기한 약 {int(h)}시간 · 현재 {int(p):,}크레딧. 예약 전 가격과 재고는 달라질 수 있으며, 원하시면 별도 결제서를 요청해 주세요."
    return ''

def compose(c):
    out = _base_compose(c)
    if not isinstance(out, str) or '지갑에서 직접 송금하지 마세요: 결제서 금액(' not in out: return out
    line = companion(c, out)
    if not line: return out
    pos = out.find('\n')
    return out[:pos] + '\n' + line + out[pos:] if pos >= 0 else out

def run(args, kit):
    return _base_run(args, kit)
