exec(open('state/a2a_match_base.py').read(), globals())
_base_find = m_find
_base_rank = m_rank
import re as _re
_NEGRE = _re.compile(r'[^.!?,~]*?(?:필요\s*없\S*|원하지\s*않\S*|원치\s*않\S*|안\s*사\S*|싫\S*|말고|빼고)')
_LAST = {'t': ''}
_SZRE = _re.compile(r'(\d+(?:\.\d+)?)\s*(kg|ml|g|l|리터|ℓ|병|구|개입)', _re.I)
_FW = ('냉장고', '원룸', '고장')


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


def _wsk():
    try:
        import json as _j
        w = _j.load(open('ops/params.json', encoding='utf-8')).get('warranty_sku') or {}
        return set(w.keys()) if isinstance(w, dict) else set()
    except Exception:
        return set()


def _isfr(u, ws):
    u = u.get('u') if 'u' in u else u
    return str(u.get('sku', '')) in ws or '냉장고' in str(u.get('name', ''))


def _fw(t):
    return any(w in (t or '') for w in _FW)


def m_find(text, data, units):
    t = _clean(text)
    _LAST['t'] = t
    r = _base_find(t, data, units)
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
    try:
        if _fw(t):
            ws = _wsk()
            fr = [u for u in (units or []) if _isfr(u, ws)]
            if fr:
                ids = {id(u) for u in fr}
                r['units'] = fr + [u for u in (r.get('units') or []) if id(u) not in ids]
    except Exception:
        pass
    return r


def _mg(o):
    q = o.get('q') or {}
    return q.get('grade') or _ou(o).get('grade')


def _fresh_first(res):
    try:
        best = {}
        for o in res:
            if _mg(o) == 'C':
                continue
            s = _ou(o).get('sku')
            h = (o.get('q') or {}).get('left_h') or 0
            if s not in best or h > best[s][0]:
                best[s] = (h, o)
        out, seen = [], set()
        for o in res:
            if _mg(o) == 'C':
                out.append(o)
                continue
            s = _ou(o).get('sku')
            if s in seen:
                if o is not best[s][1]:
                    out.append(o)
                continue
            seen.add(s)
            out.append(best[s][1])
            if o is not best[s][1]:
                out.append(o)
        return out
    except Exception:
        return res


def m_rank(opts, budget=None, want_cheap=False):
    res = _base_rank(opts, budget, want_cheap)
    try:
        res = _fresh_first(res)
        t = _LAST.get('t') or ''
        fw, ws = _fw(t), (_wsk() if _fw(t) else set())
        sc = {id(o): _spec(_ou(o), t) + (100 if fw and _isfr(_ou(o), ws) else 0) for o in res}
        ab = sorted([o for o in res if _mg(o) != 'C'], key=lambda o: -sc[id(o)])
        return ab + [o for o in res if _mg(o) == 'C']
    except Exception:
        return res


def run(args, kit):
    mk = lambda u, g, h, n='계란', s='G1': {'u': {'unit': u, 'sku': s, 'name': n, 'grade': g}, 'q': {'price': 5000, 'grade': g, 'left_h': h}}
    _LAST['t'] = ''
    r = m_rank([mk('a', 'B', 40), mk('b', 'A', 81)])
    assert r[0]['u']['unit'] == 'b', r
    _LAST['t'] = '총각김치 있어요? 신선한 걸로요'
    r = m_rank([mk('p', 'A', 140, '포천명가 포기김치 3kg', 'G2'), mk('k', 'B', 96, '한상궁김치 총각김치 2kg', 'G3')])
    assert r[0]['u']['unit'] == 'k', r
    _LAST['t'] = '원룸에 둘 거 찾아요'
    r = m_rank([mk('x', 'A', 50, '원룸 수납함', 'G5'), mk('f', 'B', 0, '삼성 냉장고 RT31CG562', 'G4e4eabdb')])
    assert r[0]['u']['unit'] == 'f', r
    W = [{'unit': 'w1', 'sku': 'G0000000a', 'name': '스파클 생수 2리터×6병', 'category': '음료', 'grade': 'B'},
         {'unit': 'w2', 'sku': 'G0000000b', 'name': '몽베스트 생수 330mLx20병', 'category': '음료', 'grade': 'B'}]
    r = m_find('생수 2리터 6병짜리 있어요?', {}, W)
    assert {u['sku'] for u in r['units']} == {'G0000000a'}, r['units']
    return {'ok': True}
