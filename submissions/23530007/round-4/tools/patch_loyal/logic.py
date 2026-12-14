import os
F = 'state/a2a_new_base.py'
B = 'state/a2a_new_base_bak_loyal.py'
HELP = '''

def _mem_q(u, q, past, P):
    try:
        M = P.get('member') or {}
        d = float(M.get('loyal_discount', 0.03)); fm = float(M.get('floor_margin', 1.08)); mx = float(M.get('max_list', 30000))
        if not past or d <= 0 or q.get('clear') or q.get('cheap') or q.get('grade') not in ('A', 'B'):
            return q
        if float(u.get('list_price') or 0) >= mx:
            return q
        p0 = int(q['price']); need = float(u.get('cost') or 0) * fm
        p = int(p0 * (1 - d)) // 10 * 10
        while p - p // 100 - 210 < need:
            p += 10
        if p >= p0:
            return q
        q2 = dict(q); q2['price'] = p; q2['floor'] = min(int(q.get('floor', p)), p); q2['mem'] = 1; q2['price0'] = p0
        return q2
    except Exception:
        return q


def _mem_head(q, past, sess, P):
    try:
        d = int(round(float((P.get('member') or {}).get('loyal_discount', 0.03)) * 100))
        if q.get('mem'):
            return '%d번째 찾아 주셔서 감사합니다. 단골 할인 %d%% 적용해 드렸어요.\\n' % (len(past) + 1, d)
        if not past and not sess.get('greet'):
            sess['greet'] = 1
            return '처음 뵙겠습니다. 다음에 오시면 단골 할인 %d%% 해 드려요.\\n' % d
    except Exception:
        pass
    return ''
'''
NEWQ = """    _pp = a['_past'] if '_past' in a else None
    if _pp is None and 'lo_past' in ns:
        try:
            _pp = ns['lo_past'](kit, who, 0.8)
        except Exception:
            _pp = []
    _pp = _pp or []
    Q0 = lambda u: S('pr_quote')(u, shelf, arm, P, now)
    Q = lambda u: _mem_q(u, Q0(u), _pp, P)"""
R = [
("    Q = lambda u: S('pr_quote')(u, shelf, arm, P, now)", NEWQ),
("'cost': u.get('cost'), 'list': u.get('list_price')})", "'cost': u.get('cost'), 'list': u.get('list_price'), 'mem': q.get('mem', 0), 'price0': q.get('price0', int(price))})"),
("        rep = head + '1번 '", "        rep = _mem_head(q, _pp, sess, P) + head + '1번 '"),
]
def run(args, kit):
    if kit.testing and (args.get('apply') or args.get('revert')):
        return {'skipped': 'testing'}
    if args.get('revert'):
        s = open(B, encoding='utf-8').read(); compile(s, F, 'exec')
        open(F, 'w', encoding='utf-8').write(s); return {'reverted': True}
    s = open(F, encoding='utf-8').read()
    if '_mem_q' in s:
        return {'already': True}
    for a, b in R:
        if s.count(a) != 1:
            return {'error': 'anchor count', 'anchor': a[:50], 'n': s.count(a)}
        s = s.replace(a, b)
    s += HELP
    compile(s, F, 'exec')
    if not args.get('apply'):
        return {'ok': 'compiled', 'len': len(s)}
    open(B, 'w', encoding='utf-8').write(open(F, encoding='utf-8').read())
    tmp = F + '.tmp'; open(tmp, 'w', encoding='utf-8').write(s); os.replace(tmp, F)
    return {'applied': True}