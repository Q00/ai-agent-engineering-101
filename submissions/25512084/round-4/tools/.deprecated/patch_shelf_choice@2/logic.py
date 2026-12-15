import os, re

PAIRS = [
  ("def find_unit(inv,cn,sku,grade,now,budget=None):",
   "LONGQ=re.compile(r'\\ub123\\ub123|\\ub354\\s*\\uae34|\\uc624\\ub798|\\uae38\\uac8c|\\uc5ec\\uc720|\\uc720\\ub3d9\\uae30\\ud55c')\n\n\ndef find_unit(inv,cn,sku,grade,now,budget=None,longest=False):"),
  ("    if not cand:return None\n    return min(cand,key=lambda z:z[0])",
   "    if not cand:return None\n    return (max(cand,key=lambda z:z[0]) if longest else min(cand,key=lambda z:z[0]))"),
  ("    got=None\n    if grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOLLOW.search(q)):\n        got=find_unit(inv,cn,mem['sku'],grade,now,budget)",
   "    longq=bool(LONGQ.search(q))\n    got=None\n    if longq and (not sk or not mem or sk.group(0).lower()==mem.get('sku')):\n        tsku=sk.group(0).lower() if sk else (mem or {}).get('sku')\n        if tsku:\n            got=find_unit(inv,cn,tsku,_pick_grade(q),now,budget,longest=True)\n    if not got and grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOLLOW.search(q)):\n        got=find_unit(inv,cn,mem['sku'],grade,now,budget)"),
  ("    if not got:\n        r,why=m.pick(q,inv,cn,now,grade,budget,0)",
   "    if not got and longq:\n        r,why=m.pick(q,inv,cn,now,_pick_grade(q),budget,0)\n        if r:\n            left,u,p,ug,urgent,s=r\n            got=(left,u,p,ug)\n    if not got:\n        r,why=m.pick(q,inv,cn,now,grade,budget,0)"),
]

SAMPLE = """import re

def find_unit(inv,cn,sku,grade,now,budget=None):
    cand=[]
    if not cand:return None
    return min(cand,key=lambda z:z[0])


def answer(args,kit):
    got=None
    if grade and mem and (not sk or sk.group(0).lower()==mem.get('sku')) and (BUY.search(q) or FOLLOW.search(q)):
        got=find_unit(inv,cn,mem['sku'],grade,now,budget)
    if not got:
        r,why=m.pick(q,inv,cn,now,grade,budget,0)
    return got
"""


def patch(src):
    new = src
    applied, missing = [], []
    for old, rep in PAIRS:
        n = new.count(old)
        if n == 0:
            missing.append(old.splitlines()[0][:70])
            continue
        new = new.replace(old, rep)
        applied.append(old.splitlines()[0][:70])
    return new, applied, missing


def run(args, kit):
    mode = str(args.get('mode') or 'dry_run')
    if mode == 'selftest':
        new, applied, missing = patch(SAMPLE)
        try:
            compile(new, 'sample', 'exec'); ce = None
        except SyntaxError as e:
            ce = str(e)
        ns = {'re': re}
        try:
            exec(compile(new, 's', 'exec'), ns)
        except Exception as e:
            return {'ok': False, 'missing': missing, 'compile_error': repr(e)}
        lg = ns.get('LONGQ')
        if lg is None:
            return {'ok': False, 'missing': missing + ['LONGQ']}
        t0 = '\uae30\ud55c\uc774 \ub354 \ub123\ub123\ud55c \uc7ac\uace0 \uc788\ub098\uc694?'
        t1 = '\uc624\ub798 \uac04\uc9c0\ub418\ub294 \uac83 \uc788\ub098\uc694?'
        t2 = 'C\ub4f1\uae09 \uc5bc\ub9c8\uc608\uc694?'
        h = [bool(lg.search(t)) for t in (t0, t1, t2)]
        return {'ok': (not missing and ce is None and h[0] and h[1] and not h[2]),
                'applied': applied, 'missing': missing, 'compile_error': ce,
                'hit0': h[0], 'hit1': h[1], 'hit2': h[2]}
    path = str(args.get('path') or 'data/merchant_core.py')
    if '..' in path:
        return {'ok': False, 'error': 'bad path'}
    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()
    new, applied, missing = patch(src)
    try:
        compile(new, path, 'exec'); ce = None
    except SyntaxError as e:
        ce = str(e)
    out = {'ok': False, 'mode': mode, 'applied': applied, 'missing': missing, 'compile_error': ce}
    if ce is not None or missing:
        return out
    if mode != 'apply':
        out.update({'ok': True, 'dry_run': True, 'bytes': len(new)})
        return out
    with open(path + '.bak_shelf2', 'w', encoding='utf-8') as f:
        f.write(src)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(new)
    os.replace(tmp, path)
    out.update({'ok': True, 'backup': path + '.bak_shelf2', 'bytes': len(new)})
    return out
