WRAP = '''

_FLOW_PRE_552 = _flow  #552
def _flow(a, kit, ns):
    try:
        text = str(a.get('text') or ''); now = time.time()
        if re.search(r'C\\s*등급|C\\s*급|떨이|처분|1원', text) and not NOC.search(text):
            P = json.load(open('ops/params.json', encoding='utf-8'))
            co = (P.get('clear') or {}).get('c_out') or {}
            if co.get('on'):
                t2 = re.sub(r'C\\s*등급|C\\s*급|등급|떨이|처분|1원|상품|물건|목록', '', text)
                if '_units' in a:
                    allu = list(a['_units'])
                else:
                    inv = ns['st_inventory'](kit); allu = list(inv.get('units', [])) + list(inv.get('stale_c', []) or [])
                if not any(_hit(u, t2) for u in allu):
                    aw = co.get('ask_words') or {}
                    lab = (P.get('forum_cout') or {}).get('labels') or {}
                    nm = {}
                    for u in allu:
                        if str(u.get('grade')).upper() != 'C': continue
                        sk = str(u.get('sku'))
                        if sk in nm: continue
                        if u.get('kind') == 'goods':
                            w = aw.get(sk)
                            if w: nm[sk] = str(w[0])
                        else:
                            nm[sk] = str(lab.get(sk) or str(u.get('name'))[:12])
                    names = [nm[k] for k in sorted(nm)]
                    if names:
                        s = int(now / 1800) % len(names)
                        names = names[s:] + names[:s]
                        n = len(names)
                        head = 'C등급은 전부 1원입니다: '
                        for k in range(n, 0, -1):
                            tail = (' 외 %d가지.' % (n - k) if k < n else '.') + ' 원하시는 이름을 말씀하시면 바로 결제서 드려요.'
                            rep = head + ' · '.join(names[:k]) + tail
                            if len(rep) <= 240 or k == 1:
                                return {'reply': rep, 'state': 'input_required'}
    except Exception:
        pass
    return _FLOW_PRE_552(a, kit, ns)
'''

def run(args, kit):
    p = 'state/a2a_new_v11.py'
    src = open(p, encoding='utf-8').read()
    if '_FLOW_PRE_552' in src:
        return {'ok': True, 'note': 'already applied'}
    new = src + WRAP
    compile(new, p, 'exec')
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'compiled': True, 'applied': False}
    import os
    open('state/a2a_new_v11_bak_552.py', 'w', encoding='utf-8').write(src)
    open(p + '.tmp', 'w', encoding='utf-8').write(new)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}