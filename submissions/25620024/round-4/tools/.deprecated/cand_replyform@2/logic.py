import re
_path = 'tools/replyform/logic.py'
with open(_path, encoding='utf-8') as f:
    _source = f.read()
if "_path = 'tools/replyform/logic.py'" in _source:
    raise RuntimeError('원본 replyform을 확인할 수 없습니다')
exec(compile(_source, _path, 'exec'), globals())
_base_run = run
_base_compose = compose

def same_use(c, missing):
    t = str(c.get('t') or '')
    if re.search(r'대체\s*(?:안|불가|싫|말|하지)|다른\s*(?:상품|제품|것)\s*(?:안|싫|말|필요\s*없)', t): return None
    if not re.search(r'대체.{0,12}(?:가능|괜찮|좋|해\s*주세요|추천|됩니다|돼요)|(?:다른|비슷한).{0,12}(?:괜찮|가능|추천|있으면|주세요)|(?:또는|혹은|아니면)', t): return None
    mtext = ' '.join(map(str, missing))
    groups = [('쌀',), ('김치',), ('나물','시금치','콩나물'), ('계란','달걀'), ('우유',), ('요거트',), ('고등어','가자미'), ('사과',), ('감귤','귤'), ('차',)]
    family = next((g for g in groups if any(w in mtext for w in g)), None)
    if not family: return None
    specs = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|ml|l|킬로그램|그램|리터|구|개입)', t, re.I)
    args = c.get('args') or {}
    quantity = args.get('quantity') or args.get('requested_quantity') or args.get('qty') or 1
    try: quantity = int(quantity)
    except (TypeError, ValueError): return None
    if quantity < 1: return None
    for x in c.get('lines') or []:
        name = str(x.get('name') or '')
        if x.get('grade') not in ('A','B') or not any(w in name for w in family): continue
        if any(str(m).replace(' ','') in name.replace(' ','') for m in missing if str(m)): continue
        if any(re.sub(r'\s+','',s).lower() not in re.sub(r'\s+','',name).lower() for s in specs): continue
        if not _grade_ok(x, args): continue
        units = [u for u in x.get('units') or [] if isinstance(u, dict) and not u.get('clear') and not u.get('reserved') and not u.get('held') and u.get('hours') is not None and u.get('hours') > 0 and u.get('price') is not None]
        if len(units) < quantity: continue
        y = dict(x); y['units'] = units
        return y
    return None

def compose(c):
    out = _base_compose(c)
    if c.get('hold_checkout') or not isinstance(out, str): return out
    marker = '지갑에서 직접 송금하지 마세요: 결제서 금액('
    if marker not in out: return out
    options = c.get('options') or []
    if len(options) < 2: return out
    names = [str(o.get('name') or '').strip() for o in options]
    if not names[0] or any(not n or '\n' in n for n in names): return out
    other = list(dict.fromkeys(n for n in names[1:] if n != names[0]))
    if not other: return out
    pos = out.find('\n', out.find(marker))
    if pos < 0: return out
    line = f'이 결제서는 {names[0]}용입니다. {", ".join(other)}도 원하시면 품목명을 적어 별도 결제서를 요청해 주세요.'
    return out[:pos] + '\n' + line + out[pos:]

def run(args, kit):
    return _base_run(args, kit)
