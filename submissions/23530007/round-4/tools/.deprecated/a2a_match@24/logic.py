exec(open('state/a2a_match_base.py').read(), globals())
_base_find = m_find
_base_rank = m_rank
import re as _re
_NEGRE = _re.compile(r'[^.!?,~]*?(?:필요\s*없\S*|원하지\s*않\S*|원치\s*않\S*|안\s*사\S*|싫\S*|말고|빼고)')
_LAST = {'t': ''}
_SZRE = _re.compile(r'(\d+(?:\.\d+)?)\s*(kg|ml|g|l|리터|ℓ|병|구|개입)', _re.I)
_STOPW = ('있나요', '있어요', '주세요', '있습니까', '있을까요', '알려', '얼마', '가격', '등급', '결제', '사장님', '안녕', '감사', '지금', '오늘', '혹시')


def _clean(text):
    t = (text or '').replace('달걀', '계란')
    out = _NEGRE.sub(' ', t).strip()
    return out if out else t


def _nz(s):
    s = _re.sub(r'\s+', '', str(s or '').lower())
    return s.replace('리터', 'l').replace('ℓ', 'l').replace('×', 'x')


def _sizes(t):
    out = []
    for a, b in _SZRE.findall(t or ''):
        b = b.lower()
        b = 'l' if b in ('리터', 'ℓ') else b
        if (a, b) not in out:
            out.append((a, b))
    return out


def _szhit(u, a, b):
    return bool(_re.search(r'(?<![\d.])' + _re.escape(a) + _re.escape(b), _nz(u.get('name', ''))))


def _spec(u, t):
    try:
        nm = _re.sub(r'\s+', '', str((u.get('u') if 'u' in u else u).get('name', '')))
        best = 0
        for w in _re.findall(r'[가-힣A-Za-z0-9]+', t or ''):
            if w[:1].isdigit():
                continue
            for L in range(len(w), 2, -1):
                if w[:L] in nm:
                    best = max(best, L)
                    break
        return best
    except Exception:
        return 0


def _subfind(t, units):
    out = []
    for u in units or []:
        nm = _re.sub(r'\s+', '', str(u.get('name', '')))
        for w in _re.findall(r'[가-힣]+', t or ''):
            if any(s in w for s in _STOPW):
                continue
            if any(w[:L] in nm for L in range(len(w), 2, -1)):
                out.append(u)
                break
    return out


def m_find(text, data, units):
    t = _clean(text)
    _LAST['t'] = t
    r = _base_find(t, data, units)
    try:
        if not r.get('units'):
            sf = _subfind(t, units)
            if sf:
                r['units'] = sf
                r['list_mode'] = False
    except Exception:
        pass
    try:
        sz = _sizes(t)
        if sz and r.get('units'):
            us = r['units']
            al = [u for u in us if all(_szhit(u, a, b) for a, b in sz)]
            an = al or [u for u in us if any(_szhit(u, a, b) for a, b in sz)]
            if an:
                r['units'] = an
                if '뭐' not in t and '종류' not in t:
                    r['list_mode'] = False
    except Exception:
        pass
    try:
        keys = [k for k in (r.get('keys') or []) if k in t]
        if len(r['units']) > 1:
            def pos(u):
                s = str(u.get('name', '')) + ' ' + str(u.get('category', ''))
                ps = [t.find(k) for k in keys if k in s and t.find(k) >= 0]
                return min(ps) if ps else 9999
            order = {id(u): i for i, u in enumerate(r['units'])}
            r['units'] = sorted(r['units'], key=lambda u: (-_spec(u, t), pos(u), order[id(u)]))
    except Exception:
        pass
    return r


def _mg(o):
    q = o.get('q') or {}
    return q.get('grade') or _ou(o).get('grade')


def _firsth():
    try:
        import json as _j
        return float(_j.load(open('ops/params.json', encoding='utf-8'))['clear']['before_c']['first_h'])
    except Exception:
        return 24.0


def _ch(o):
    try:
        u = _ou(o)
        lh = float((o.get('q') or {}).get('left_h') or 0)
        sh = (float(u.get('expires_at')) - float(u.get('supplied_at'))) / 3600.0
        return lh - 0.45 * sh
    except Exception:
        return float((o.get('q') or {}).get('left_h') or 0)


def _fresh_first(res):
    try:
        fh = _firsth()
        idx = {id(o): i for i, o in enumerate(res)}
        grp, ords = {}, []
        for o in res:
            if _mg(o) == 'C':
                continue
            s = _ou(o).get('sku')
            if s not in grp:
                grp[s] = []
                ords.append(s)
            grp[s].append(o)

        def key(o):
            c = _ch(o)
            urg = 0 < c < fh
            return (0 if urg else 1, 0 if urg else (0 if _mg(o) == 'A' else 1), c if c > 0 else 1e9, idx[id(o)])
        out = []
        for s in ords:
            out += sorted(grp[s], key=key)
        return out + [o for o in res if _mg(o) == 'C']
    except Exception:
        return res


def m_rank(opts, budget=None, want_cheap=False):
    res = _base_rank(opts, budget, want_cheap)
    try:
        res = _fresh_first(res)
        t = _LAST.get('t') or ''
        sc = {id(o): _spec(_ou(o), t) for o in res}
        ab = sorted([o for o in res if _mg(o) != 'C'], key=lambda o: -sc[id(o)])
        return ab + [o for o in res if _mg(o) == 'C']
    except Exception:
        return res


def run(args, kit):
    mk = lambda u, g, h, n='계란', s='G1': {'u': {'unit': u, 'sku': s, 'name': n, 'grade': g}, 'q': {'price': 5000, 'grade': g, 'left_h': h}}
    _LAST['t'] = ''
    r = m_rank([mk('a', 'B', 40), mk('b', 'A', 81)])
    assert r[0]['u']['unit'] == 'b', r
    r = m_rank([mk('c', 'C', 90), mk('b', 'B', 81), mk('a', 'B', 40)])
    assert r[0]['u']['unit'] == 'a' and r[-1]['u']['unit'] == 'c', r
    assert _spec({'name': '총각김치 2kg'}, '총각김치는요') == 4
    T = [{'unit': 't1', 'sku': 'G0000000t', 'name': '3초떡볶이(230g) 4팩 (보통맛)', 'category': '식품>김치/반찬/즉석요리>즉석조리식품', 'grade': 'B'}]
    r = m_find('떡볶이 있나요?', {}, T)
    assert [u['unit'] for u in r['units']] == ['t1'], r
    return {'ok': True}