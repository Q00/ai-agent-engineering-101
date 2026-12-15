exec(open('state/a2a_match_base.py').read(), globals())
_base_find = m_find
_base_rank = m_rank
import re as _re
_NEGRE = _re.compile(r'[^.!?,~]*?(?:필요\s*없\S*|원하지\s*않\S*|원치\s*않\S*|안\s*사\S*|싫\S*|말고|빼고)')
_LAST = {'t': ''}


def _clean(text):
    t = (text or '').replace('달걀', '계란')
    out = _NEGRE.sub(' ', t).strip()
    return out if out else t


def _spec(u, t):
    try:
        nm = _re.sub(r'\s+', '', str((u.get('u') if 'u' in u else u).get('name', '')))
        best = 0
        for w in _re.findall(r'[가-힣A-Za-z0-9]+', t or ''):
            for L in range(len(w), 2, -1):
                if w[:L] in nm:
                    best = max(best, L)
                    break
        return best
    except Exception:
        return 0


def m_find(text, data, units):
    t = _clean(text)
    _LAST['t'] = t
    r = _base_find(t, data, units)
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
    r = m_rank([mk('c', 'C', 90), mk('a', 'B', 40), mk('b', 'B', 81)])
    assert r[0]['u']['unit'] == 'b' and r[-1]['u']['unit'] == 'c', r
    _LAST['t'] = '총각김치 있어요? 신선한 걸로요'
    r = m_rank([mk('p', 'A', 140, '포천명가 포기김치 3kg', 'G2'), mk('k', 'B', 96, '한상궁김치 총각김치 2kg', 'G3')])
    assert r[0]['u']['unit'] == 'k', r
    _LAST['t'] = '총각김치는요'
    assert _spec({'name': '총각김치 2kg'}, _LAST['t']) == 4
    return {'ok': True}