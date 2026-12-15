import re, os
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if '#494' in s:
        return {'ok': True, 'note': 'already patched'}
    a = "(있|없|혹시|주세|찾|사고|얼마|가격)"
    b = "(있|없|혹시|주세|찾|사고|얼마|가격|마실|오후|사장|현재|처음|어제|오늘|며칠|먹을|안녕|감사|저희|제가|우리|아까|예전)"
    if a not in s:
        return {'ok': False, 'err': 'anchor1'}
    s2 = s.replace(a, b, 1)
    anc = "            if not line and wd:"
    if anc not in s2:
        return {'ok': False, 'err': 'anchor2'}
    ins = "            wd = _catword494(text) or wd  #494" + chr(10) + "            if wd and not miss: line = ''" + chr(10)
    s2 = s2.replace(anc, ins + anc, 1)
    s2 += chr(10) + "def _catword494(text):" + chr(10)
    s2 += "    try:" + chr(10)
    s2 += "        import httpx" + chr(10)
    s2 += "        cat = httpx.get('https://market.ourolabs.ai/api/catalog', timeout=2.5).json()" + chr(10)
    s2 += "        toks = set()" + chr(10)
    s2 += "        for c in cat:" + chr(10)
    s2 += "            for t in re.findall(r'[가-힣]{2,}', str(c.get('name'))): toks.add(t)" + chr(10)
    s2 += "        for w in re.findall(r'[가-힣]{2,}', text):" + chr(10)
    s2 += "            for x in (w, re.sub(r'(은|는|이|가|을|를|도|이나|나|랑|과|와)$', '', w)):" + chr(10)
    s2 += "                if len(x) >= 2 and x in toks and not _npw(x) and not x.startswith(('마실','오후','사장','현재','처음','어제','며칠','먹을')): return x" + chr(10)
    s2 += "    except Exception: pass" + chr(10)
    s2 += "    return ''" + chr(10)
    try:
        compile(s2, p, 'exec')
    except Exception as e:
        return {'ok': False, 'err': str(e)[:200]}
    if not args.get('apply') or kit.testing:
        return {'ok': True, 'dry': True}
    open('state/a2a_new_v11_bak_494.py', 'w', encoding='utf-8').write(s)
    open(p + '.tmp', 'w', encoding='utf-8').write(s2)
    os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': True}
