import re, os

HELP = '''
def _mctx():
    import json as _j
    def ld(p):
        try: return json.load(open(p, encoding='utf-8'))
        except Exception: return {}
    rd = ld('state/reply_dict.json'); al = ld('state/aliases.json'); pr = ld('ops/params.json')
    bad = {'집', '남은', '오늘', '지금', '내일', '이번'} | set(str(x) for x in (rd.get('not_product_words') or []))
    m = al.get('modifiers'); bad |= set(str(x) for x in (m.keys() if isinstance(m, dict) else (m or [])))
    def sk(o):
        s = set()
        if isinstance(o, dict): o = list(o.keys()) if not o.get('sku') else [o]
        for x in (o or []):
            if isinstance(x, str): s.add(x)
            elif isinstance(x, (list, tuple)) and x: s.add(str(x[0]))
            elif isinstance(x, dict) and x.get('sku'): s.add(str(x['sku']))
        return s
    dp = pr.get('depth') or {}
    return {'bad': bad, 'word': al.get('word') or {}, 'cat': al.get('category') or {}, 'nim': set(str(x) for x in (rd.get('not_in_market_words') or [])), 'tg': sk(dp.get('targets')), 'nb': sk(dp.get('no_buy'))}

def _mrule(ws, mins):
    c = _mctx(); pro = []; nim = []; oth = []
    for w in ws:
        b = re.sub(r'(은|는|이|가|을|를|도|이나|나|와|과|랑|이랑)$', '', w) if len(w) > 2 else w
        if w in c['nim'] or b in c['nim']: nim.append(b)
        elif any(k in c['word'] and any(s in c['tg'] and s not in c['nb'] for s in c['word'][k]) for k in (w, b)): pro.append(b)
        else: oth.append(b)
    def jp(x, a, b2): return a if x and 0xAC00 <= ord(x[-1]) <= 0xD7A3 and (ord(x[-1]) - 0xAC00) % 28 else b2
    out = []
    if pro: out.append('아쉽게도 ' + '·'.join(pro) + jp(pro[-1], '은', '는') + ' 지금 없어요. 약 %d분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.' % mins)
    if nim: out.append('아쉽게도 ' + '·'.join(nim) + jp(nim[-1], '은', '는') + ' 이 시장에서 파는 가게가 없어요.')
    if oth: out.append('아쉽게도 ' + '·'.join(oth) + jp(oth[-1], '은', '는') + ' 저희가 들여오지 않는 물건이에요.')
    return ' '.join(out)

'''

OLD_RET = "    return '아쉽게도 ' + '·'.join(ok[:4]) + _p + ' 지금 없어요. 약 %d분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.' % mins\n"
NEW_RET = "    return _mrule(ok[:4], mins)\n"
OLD_WD = """            miss = _miss(units, text, '', '')
            line = _mline(miss, mins) if miss else ''
            wd = ''
            for w in re.findall(r'[가-힣]{2,}', text):
                if not re.match(r'(있|없|혹시|주세|찾|사고|얼마|가격)', w) and not _npw(w):
                    wd = re.sub(r'(은|는|이|가|을|를|도|이나|나)$', '', w) if len(w) > 2 else w; break
            if not line and wd:
                line = '아쉽게도 %s는 지금 없어요. 약 %d분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.' % (wd, mins)
            line = line or '아쉽게도 그 물건은 지금 없어요.'
"""
NEW_WD = """            _c = _mctx()
            for _k, _sl in _c['cat'].items():
                if _k in text:
                    _al = [u for u in units if str(u.get('grade')).upper() in ('A', 'B') and str(u.get('sku')) in _sl]
                    if _al:
                        try: _r3 = _f7(dict(a, text=_al[0]['sku']), kit, ns)
                        except Exception: _r3 = None
                        if isinstance(_r3, dict) and _r3.get('data'): return _r3
            miss = _miss(units, text, '', '')
            line = _mline(miss, mins) if miss else ''
            wd = ''
            for w in re.findall(r'[가-힣]{2,}', text):
                if re.match(r'(있|없|혹시|주세|찾|사고|얼마|가격)', w) or _npw(w): continue
                b = re.sub(r'(은|는|이|가|을|를|도|이나|나|와|과|랑|이랑)$', '', w) if len(w) > 2 else w
                if w in _c['bad'] or b in _c['bad']: continue
                if b in _c['word'] or b in _c['cat'] or w in _c['nim'] or b in _c['nim']: wd = b
                break
            if not line and wd:
                line = _mrule([wd], mins)
            line = line or '아쉽게도 그 물건은 지금 없어요.'
"""

def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if '_mrule' in s: return {'error': 'already patched'}
    for o in (OLD_RET, OLD_WD, "def _mline(miss, mins):\n"):
        if o not in s: return {'error': 'patch point missing', 'o': o[:40]}
    n = s.replace(OLD_RET, NEW_RET).replace(OLD_WD, NEW_WD).replace("def _mline(miss, mins):\n", HELP + "def _mline(miss, mins):\n")
    compile(n, 'a2a_new_v11', 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_miss3.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(n); os.replace(p + '.tmp', p)
        return {'applied': True}
    return {'applied': False, 'compiles': True}