def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if '_ask541' in s:
        return {'already': True}
    a1 = 'def _ricec(u, now=None):'
    a2 = "        if e is None: return bool(((P.get('clear') or {}).get('c_out') or {}).get('on'))"
    a3 = "if str(u.get('grade')).upper() != 'C' or _ricec(u, now)]; sc = []"
    for a in (a1, a2, a3):
        if s.count(a) != 1:
            return {'error': 'anchor', 'a': a[:40], 'n': s.count(a)}
    s = s.replace(a1, 'def _ricec(u, now=None, text=None):')
    s = s.replace(a2, "        if e is None: return _ask541(u, text, P)")
    s = s.replace(a3, "if str(u.get('grade')).upper() != 'C' or _ricec(u, now, text)]; sc = []")
    s += '''

def _ask541(u, text, P):
    try:
        co = (P.get('clear') or {}).get('c_out') or {}
        if not co.get('on') or not text: return False
        ws = (co.get('ask_words') or {}).get(str(u.get('sku'))) or []
        for w in ws:
            i = 0
            while True:
                j = text.find(w, i)
                if j < 0: break
                aft = text[j + len(w):j + len(w) + 8].lstrip()
                if aft[:1] in ('은', '는', '이', '가', '을', '를', '도', '랑', '나', '은', '만'): aft = aft[1:].lstrip()
                if not aft.startswith(('말고', '빼고', '필요 없', '필요없', '아니')): return True
                i = j + len(w)
        return False
    except Exception:
        return False
'''
    compile(s, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_541.py', 'w', encoding='utf-8').write(open(p, encoding='utf-8').read())
        open(p + '.tmp', 'w', encoding='utf-8').write(s)
        import os
        os.replace(p + '.tmp', p)
        return {'applied': True}
    return {'compiled': True}