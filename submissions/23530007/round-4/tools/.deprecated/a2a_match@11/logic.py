exec(open('state/a2a_match_base.py').read(), globals())
_base_find = m_find
_base_rank = m_rank
import re as _re
_NEGRE = _re.compile(r'[^.!?,~]*?(?:필요\s*없\S*|원하지\s*않\S*|원치\s*않\S*|안\s*사\S*|싫\S*|말고|빼고)')
_CWANT = _re.compile(r'떨이|처분|싸게|싼\s*거|싼거|C\s*등급|C\s*도|C\s*급|씨\s*등급')
_WANTC = [False]


def _clean(text):
    t = (text or '').replace('달걀', '계란')
    out = _NEGRE.sub(' ', t).strip()
    return out if out else t


def m_find(text, data, units):
    t = _clean(text)
    try:
        _WANTC[0] = bool(_CWANT.search(_NEGRE.sub(' ', text or '').replace('달걀', '계란')))
    except Exception:
        _WANTC[0] = False
    r = _base_find(t, data, units)
    try:
        keys = [k for k in (r.get('keys') or []) if k in t]
        if keys and len(r['units']) > 1:
            def pos(u):
                s = str(u.get('name', '')) + ' ' + str(u.get('category', ''))
                ps = [t.find(k) for k in keys if k in s and t.find(k) >= 0]
                return min(ps) if ps else 9999
            order = {id(u): i for i, u in enumerate(r['units'])}
            r['units'] = sorted(r['units'], key=lambda u: (pos(u), order[id(u)]))
    except Exception:
        pass
    return r


def m_rank(opts, budget=None, want_cheap=False):
    res = _base_rank(opts, budget, want_cheap)
    try:
        def g(o):
            q = o.get('q') or {}
            return q.get('grade') or _ou(o).get('grade')
        ab = [o for o in res if g(o) != 'C']
        c = [o for o in res if g(o) == 'C']
        if _WANTC[0] and c:
            return c + ab
        return ab + c
    except Exception:
        return res


def run(args, kit):
    R = lambda r: m_rank([{'u': u, 'q': {'price': 5000, 'grade': u['grade']}} for u in r['units']])
    r = m_find('달걀 있나요?', {}, U0)
    assert R(r)[0]['u']['sku'] == 'G00000005', r
    r = m_find('쌀은 필요 없고 계란 주세요', {}, U0)
    assert R(r)[0]['u']['sku'] == 'G00000005', r
    r = m_find('쌈채소 말고 콩나물 주세요. 두부는 원하지 않아요', {}, U0)
    assert R(r)[0]['u']['sku'] == 'G00000004', r
    r = m_find('채소 있나요?', {}, U0)
    assert R(r)[0]['u']['grade'] != 'C', [o['u']['sku'] for o in R(r)]
    r = m_find('쌀 있나요?', {}, U0)
    assert R(r)[0]['u']['sku'] == 'G00000001'
    r = m_find('계란이랑 쌀 주세요', {}, U0)
    assert r['units'][0]['sku'] == 'G00000005', [u['sku'] for u in r['units']]
    m_find('쌀 C등급 떨이 있어요?', {}, U0)
    assert _WANTC[0]
    m_find('쌀 C 빼고 주세요', {}, U0)
    assert not _WANTC[0]
    return {'ok': True}