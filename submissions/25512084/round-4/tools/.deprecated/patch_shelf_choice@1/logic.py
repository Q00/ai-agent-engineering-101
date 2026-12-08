import os, re, json

PAIRS = [
  ("def find_unit(inv,cn,sku,grade,now,budget=None):",
   "def find_unit(inv,cn,sku,grade,now,budget=None,longest=False):"),
  ("    if not cand:return None\n    return min(cand,key=lambda z:z[0])",
   "    if not cand:return None\n    return (max(cand,key=lambda z:z[0]) if longest else min(cand,key=lambda z:z[0]))"),
  ("    got=None\n    if grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOLLOW.search(q)):\n        got=find_unit(inv,cn,mem['sku'],grade,now,budget)",
   "    longq=bool(re.search(r'\u3131|\ub123\ub123|\ub354\\s*\uae34|\uc624\ub798|\uae38\uac8c|\uc5ec\uc720',q)) or ('\uae30\ud55c' in q and '\uae34' in q)\n    got=None\n    if mem and longq and (not sk or sk.group(0).lower()==mem.get('sku')):\n        got=find_unit(inv,cn,mem['sku'],grade if grade else None,now,budget,longest=True)\n    if not got and grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOLLOW.search(q)):\n        got=find_unit(inv,cn,mem['sku'],grade,now,budget)"),
]

SAMPLE = """def find_unit(inv,cn,sku,grade,now,budget=None):
    cand=[]
    if not cand:return None
    return min(cand,key=lambda z:z[0])


def answer(args,kit):
    got=None
    if grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOLLOW.search(q)):
        got=find_unit(inv,cn,mem['sku'],grade,now,budget)
    return got
"""


def patch(src):
    new = src
    applied, missing = [], []
    for old, rep in PAIRS:
        n = new.count(old)
        if n == 0:
            missing.append(old.splitlines()[0][:60])
            continue
        new = new.replace(old, rep)
        applied.append({'pattern': old.splitlines()[0][:60], 'count': n})
    return new, applied, missing


def run(args, kit):
    mode = str(args.get('mode') or 'dry_run')
    if mode == 'selftest':
        new, applied, missing = patch(SAMPLE)
        try:
            compile(new, 'sample', 'exec')
            ce = None
        except SyntaxError as e:
            ce = str(e)
        return {'ok': (not missing and ce is None), 'applied': applied, 'missing': missing, 'compile_error': ce,
                'has_max': 'max(cand' in new, 'has_longq': 'longq' in new}
    path = str(args.get('path') or 'data/merchant_core.py')
    if '..' in path:
        return {'ok': False, 'error': 'bad path'}
    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()
    new, applied, missing = patch(src)
    try:
        compile(new, path, 'exec')
        ce = None
    except SyntaxError as e:
        ce = str(e)
    out = {'ok': False, 'mode': mode, 'applied': applied, 'missing': missing, 'compile_error': ce}
    if ce is not None or missing:
        return out
    if mode != 'apply':
        out['ok'] = True
        out['dry_run'] = True
        out['bytes'] = len(new)
        return out
    bak = path + '.bak_shelf'
    with open(bak, 'w', encoding='utf-8') as f:
        f.write(src)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(new)
    os.replace(tmp, path)
    out.update({'ok': True, 'backup': bak, 'bytes': len(new)})
    return out
