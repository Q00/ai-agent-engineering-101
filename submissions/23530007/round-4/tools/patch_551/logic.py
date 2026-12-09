def run(args, kit):
    p = 'state/a2a_new_v11.py'
    src = open(p, encoding='utf-8').read()
    if '_FLOW_PRE_551' in src:
        return {'already': True}
    add = '''

_FLOW_PRE_551 = _flow  #551
def _flow(a, kit, ns):
    try:
        text = str(a.get('text') or ''); now = time.time()
        if re.search(r'C\\s*등급|C\\s*급|떨이|처분|1원', text) and not NOC.search(text):
            P = json.load(open('ops/params.json', encoding='utf-8'))
            if ((P.get('clear') or {}).get('c_out') or {}).get('on'):
                if '_units' in a:
                    allu = list(a['_units'])
                else:
                    inv = ns['st_inventory'](kit); allu = list(inv.get('units', [])) + list(inv.get('stale_c', []) or [])
                if not any(_hit(u, text) for u in allu):
                    seen = {}
                    for u in allu:
                        if str(u.get('grade')).upper() == 'C' and str(u.get('sku')) not in seen:
                            seen[str(u.get('sku'))] = u
                    cu = [seen[k] for k in sorted(seen)]
                    if cu:
                        s = int(now / 1800) % len(cu)
                        sel = (cu[s:] + cu[:s])[:8]
                        rc = _FLOW_PRE_551(dict(a, _units=sel, text='C등급 목록 알려 주세요'), kit, ns)
                        if isinstance(rc, dict) and rc.get('data'):
                            if len(cu) > 8:
                                rc['reply'] = str(rc.get('reply') or '') + '\\n이 밖에 C등급 %d가지가 더 있어요. 이름을 말씀해 주시면 바로 드려요.' % (len(cu) - 8)
                            return rc
    except Exception:
        pass
    return _FLOW_PRE_551(a, kit, ns)
'''
    new = src + add
    compile(new, 'x', 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_551.py', 'w', encoding='utf-8').write(src)
        open(p + '.tmp', 'w', encoding='utf-8').write(new)
        import os
        os.replace(p + '.tmp', p)
        return {'applied': True}
    return {'compiled': True}
