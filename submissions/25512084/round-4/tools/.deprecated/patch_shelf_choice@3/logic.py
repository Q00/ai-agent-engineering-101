import os, re

OLD = ("    longq=bool(re.search(r'\u3131|\ub123\ub123|\ub354\\s*\uae34|\uc624\ub798|\uae38\uac8c|\uc5ec\uc720',q)) or ('\uae30\ud55c' in q and '\uae34' in q)\n"
       "    got=None\n"
       "    if mem and longq and (not sk or sk.group(0).lower()==mem.get('sku')):\n"
       "        got=find_unit(inv,cn,mem['sku'],grade if grade else None,now,budget,longest=True)")

NEW = ("    longq=bool(re.search(r'\ub125\ub125|\ub123\ub123|\ub354\\s*\uae34|\uc624\ub798|\uae38\uac8c|\uc5ec\uc720|\uae30\ud55c',q))\n"
       "    got=None\n"
       "    if longq:\n"
       "        tsku=sk.group(0).lower() if sk else (mem or {}).get('sku')\n"
       "        if tsku:got=find_unit(inv,cn,tsku,_pick_grade(q),now,budget,longest=True)")


def patch(src):
    n = src.count(OLD)
    if n == 0:
        return src, 0
    return src.replace(OLD, NEW), n


def run(args, kit):
    mode = str(args.get('mode') or 'dry_run')
    if mode == 'selftest':
        rx = r'\ub125\ub125|\ub123\ub123|\ub354\s*\uae34|\uc624\ub798|\uae38\uac8c|\uc5ec\uc720|\uae30\ud55c'
        tests = ['\uae30\ud55c\uc774 \ub354 \ub123\ub123\ud55c \uac83 \uc788\ub098\uc694?',
                 '\uc624\ub798 \uac04\uc9c0\ub418\ub294 \uc7ac\uace0?',
                 'C\ub4f1\uae09 \uc5bc\ub9c8\uc608\uc694?']
        h = [bool(re.search(rx, t)) for t in tests]
        bad = '예산' 
        return {'ok': h[0] and h[1] and not h[2], 'hit0': h[0], 'hit1': h[1], 'hit2': h[2], 'has_bad': bad}
    path = str(args.get('path') or 'data/merchant_core.py')
    if '..' in path:
        return {'ok': False, 'error': 'bad path'}
    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()
    new, n = patch(src)
    out = {'ok': False, 'mode': mode, 'count': n, 'old_remaining': new.count(OLD)}
    if n == 0:
        out['error'] = 'pattern not found (already patched?)'
        out['ok'] = 'longest=True' in src and "_pick_grade(q),now,budget,longest=True" in src
        return out
    try:
        compile(new, path, 'exec'); ce = None
    except SyntaxError as e:
        ce = str(e)
    out['compile_error'] = ce
    if ce is not None:
        return out
    if mode != 'apply':
        out.update({'ok': True, 'dry_run': True, 'bytes': len(new)})
        return out
    with open(path + '.bak_shelf3', 'w', encoding='utf-8') as f:
        f.write(src)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(new)
    os.replace(tmp, path)
    out.update({'ok': True, 'backup': path + '.bak_shelf3', 'bytes': len(new)})
    return out
