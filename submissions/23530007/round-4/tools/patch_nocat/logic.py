import os

HELP = '''

def _nocat(w, kit):
    try:
        import time, httpx
        p = 'state/a2a_catnames.txt'
        txt = ''
        try:
            if time.time() - os.path.getmtime(p) < 21600:
                txt = open(p, encoding='utf-8').read()
        except Exception:
            txt = ''
        if not txt:
            rows = httpx.get(kit.market + '/api/catalog', timeout=8).json()
            txt = '\\n'.join(str(x.get('name')) + ' ' + str(x.get('category')) for x in rows)
            try:
                open(p + '.tmp', 'w', encoding='utf-8').write(txt)
                os.replace(p + '.tmp', p)
            except Exception:
                pass
        return bool(w) and len(txt) > 1000 and w not in txt
    except Exception:
        return False
'''

OLD1 = "            line = line or '죄송해요, 그 물건은 지금 저희 가게에 없어요.'\n"
NEW1 = OLD1 + "            _nc = bool(wd) and _nocat(wd, kit)\n            if _nc:\n                line = '죄송해요, %s는 이 시장 도매 목록에 없는 품목이라 저희뿐 아니라 다른 가게에서도 구하기 어려우실 거예요.' % wd\n"
OLD2 = "            r2 = None\n            if alt and not re.search("
NEW2 = "            r2 = None\n            if _nc: alt = []\n            if alt and not re.search("

def run(args, kit):
    f = 'state/a2a_new_v11.py'
    s = open(f, encoding='utf-8').read()
    if '_nocat(' in s:
        return {'ok': True, 'already': True}
    if OLD1 not in s or OLD2 not in s:
        return {'ok': False, 'err': 'anchor missing', 'o1': OLD1 in s, 'o2': OLD2 in s}
    n = s.replace(OLD1, NEW1, 1).replace(OLD2, NEW2, 1) + HELP
    compile(n, f, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_nocat.py', 'w', encoding='utf-8').write(s)
        open(f + '.tmp', 'w', encoding='utf-8').write(n)
        os.replace(f + '.tmp', f)
    return {'ok': True, 'applied': bool(args.get('apply')) and not kit.testing, 'len': len(n)}
