def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if '#wordfix' in s:
        return {'already': True}
    a1 = "            miss = _miss(units, text, '', '')\n"
    a2 = "            kmap = {'망고'"
    a3 = "            _nc = bool(wd) and _nocat(wd, kit)\n"
    if s.count(a1) != 1 or s.count(a2) != 1 or s.count(a3) != 1:
        return {'error': 'anchor'}
    ins1 = (
"            _mg = re.search(r'G[0-9a-fA-F]{8}', text)  #wordfix\n"
"            if _mg:\n"
"                try:\n"
"                    _rg = _f7(dict(a, text=_mg.group(0)), kit, ns)\n"
"                    if isinstance(_rg, dict) and _rg.get('data'): return _rg\n"
"                except Exception: pass\n"
"            _tw = set(re.sub(r'(은|는|이|가|을|를|도|이나|나|와|과|랑)$', '', w) for w in re.findall(r'[가-힣]{2,}', text))\n"
"            for _u in units:\n"
"                if str(_u.get('grade')).upper() not in ('A', 'B'): continue\n"
"                _ks = [k for k in re.findall(r'[가-힣]{2,}', str(_u.get('name')) + ' ' + str(_u.get('category'))) if k not in ('신선', '식품')]\n"
"                if any(k in _tw for k in _ks):\n"
"                    try:\n"
"                        _r3 = _f7(dict(a, text=_u['sku']), kit, ns)\n"
"                        if isinstance(_r3, dict) and _r3.get('data'): return _r3\n"
"                    except Exception: pass\n"
"                    break\n")
    ins2 = "            if not miss: line = '찾으시는 물건 이름을 알려 주시면 바로 찾아 드릴게요.'  #wordfix2\n"
    n = s.replace(a1, ins1 + a1).replace(a2, ins2 + a2)
    n = n.replace(a3, "            _nc = bool(miss) and bool(wd) and _nocat(wd, kit)\n")
    compile(n, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_wordfix.py', 'w', encoding='utf-8').write(s)
        open(p, 'w', encoding='utf-8').write(n)
        return {'applied': True}
    return {'ok': True}