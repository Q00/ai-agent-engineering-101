import os, shutil
P = 'state/a2a_new_v11.py'
REP = [
 ("def _miss(units, text, rep):\n    names = ' '.join(str(u.get('name') or '') for u in units if _veg_ok(u, text))\n",
  "def _miss(units, text, rep, ds=None):\n    names = ' '.join(str(u.get('name') or '') for u in units if _veg_ok(u, text) and (ds is None or (u.get('sku') and str(u.get('sku')) in ds)))\n"),
 ("            miss = _miss(units, text, '')\n", "            miss = _miss(units, text, '', '')\n"),
 ("            miss = found + [w for w in _miss(units, text, rep) if w not in found]\n",
  "            miss = found + [w for w in _miss(units, text, rep, json.dumps(r.get('data'), ensure_ascii=False)) if w not in found]\n"),
 ("            if re.search(r'전부|모두|다 살|다 주', text):", "            if re.search(r'전부|모두|다 살|다 주|\\d+\\s*번', text):"),
 ("    return '아쉽게도 ' + '·'.join(ok[:4]) + '는 지금 없어요.", "    _j = ok[:4][-1] if ok else ''\n    _p = '은' if _j and 0xAC00 <= ord(_j[-1]) <= 0xD7A3 and (ord(_j[-1]) - 0xAC00) % 28 else '는'\n    return '아쉽게도 ' + '·'.join(ok[:4]) + _p + ' 지금 없어요."),
]
def run(args, kit):
    src = open(P, encoding='utf-8').read()
    miss = [a[:50] for a, b in REP if a not in src]
    if miss: return {'error': 'patch point missing', 'at': miss}
    for a, b in REP: src = src.replace(a, b, 1)
    compile(src, P, 'exec')
    if not args.get('apply') or kit.testing: return {'ok': True, 'dry': True, 'len': len(src)}
    shutil.copy(P, 'state/a2a_new_v11_bak_miss2.py')
    open(P + '.tmp', 'w', encoding='utf-8').write(src); os.replace(P + '.tmp', P)
    return {'ok': True, 'applied': True, 'len': len(src)}
