import os, re

OLD = ("    got=None\n"
       "    if longq:\n"
       "        tsku=sk.group(0).lower() if sk else (mem or {}).get('sku')\n"
       "        if tsku:got=find_unit(inv,cn,tsku,_pick_grade(q),now,budget,longest=True)")

NEW = ("    got=None\n"
       "    if longq:\n"
       "        tsku=sk.group(0).lower() if sk else (mem or {}).get('sku')\n"
       "        if not tsku:\n"
       "            r0,_w0=m.pick(q,inv,cn,now,_pick_grade(q),budget,0)\n"
       "            if r0:tsku=str(r0[1].get('sku','')).lower()\n"
       "        if not tsku:\n"
       "            r0,_w0=m.pick(q,inv,cn,now,None,budget,0)\n"
       "            if r0:tsku=str(r0[1].get('sku','')).lower()\n"
       "        if tsku:got=find_unit(inv,cn,tsku,_pick_grade(q),now,budget,longest=True)")


def run(args, kit):
    mode = str(args.get('mode') or 'dry_run')
    if mode == 'selftest':
        rx = r'\ub125\ub125|\ub123\ub123|\ub354\s*\uae34|\uc624\ub798|\uae38\uac8c|\uc5ec\uc720|\uae30\ud55c'
        h = [bool(re.search(rx, t)) for t in ['\uae30\ud55c\uc774 \ub354 \ub123\ub123\ud55c \uc7ac\uace0?',
                                             '\uc624\ub798 \uac04\uc9c0\ub418\ub294 \uc7ac\uace0?',
                                             'C\ub4f1\uae09 \uc5bc\ub9c8\uc608\uc694?']]
        return {'ok': h[0] and h[1] and not h[2], 'hit0': h[0], 'hit1': h[1], 'hit2': h[2]}
    path = str(args.get('path') or 'data/merchant_core.py')
    if '..' in path:
        return {'ok': False, 'error': 'bad path'}
    with open(path, 'r', encoding='utf-8') as f:
        src = f.read()
    n = src.count(OLD)
    out = {'ok': False, 'mode': mode, 'count': n, 'old_remaining': n}
    if n == 0:
        out['error'] = 'pattern not found (already patched?)'
        out['ok'] = 'if not tsku:' in src
        return out
    new = src.replace(OLD, NEW)
    try:
        compile(new, path, 'exec'); ce = None
    except SyntaxError as e:
        ce = str(e)
    out['compile_error'] = ce
    out['old_remaining'] = new.count(OLD)
    if ce is not None:
        return out
    out['applied'] = n
    if mode != 'apply':
        out.update({'ok': True, 'dry_run': True, 'bytes': len(new)})
        return out
    with open(path + '.bak_shelf4', 'w', encoding='utf-8') as f:
        f.write(src)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(new)
    os.replace(tmp, path)
    out.update({'ok': True, 'backup': path + '.bak_shelf4', 'bytes': len(new)})
    return out
