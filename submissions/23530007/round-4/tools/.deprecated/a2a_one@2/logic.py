import json, os, time, re
NX = 'state/a2a_next.json'
TAIL = 'buy에 가게 이름 yms979만 넣으세요(주문서를 옮겨 적지 마세요).'


def _load(args):
    if '_nx' in args:
        return args['_nx']
    try:
        d = json.load(open(NX, encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(kit, args, d):
    if '_nx' in args or getattr(kit, 'testing', False):
        if '_nx' in args:
            args['_nx'].clear(); args['_nx'].update(d)
        return
    try:
        tmp = NX + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, NX)
    except Exception:
        pass


def _tail(t):
    t = str(t or '')
    t = re.sub(r'모두 사시려면.*?넣어도 됩니다\.?', '', t, flags=re.S)
    t = re.sub(r'1번은 buy에[^.]*넣어도 됩니다\.?', '', t)
    t = re.sub(r'\s*buy에 가게 이름 yms979만 넣으시면 결제됩니다\.?', '', t)
    t = re.sub(r'\s{2,}', ' ', t).rstrip()
    return (t + ' ' + TAIL).strip()


def _desc(c):
    if not isinstance(c, dict):
        return ''
    s = str(c.get('name') or c.get('sku') or '')
    if c.get('grade'):
        s += ' %s등급' % c['grade']
    try:
        s += ' %s원' % format(int(c.get('price')), ',')
    except Exception:
        pass
    return s.strip()


def _one(data, c):
    d = dict(data or {})
    d['checkouts'] = [c]
    if isinstance(c, dict):
        for k in ('checkout_jwt', 'sku', 'name', 'grade', 'price', 'list_price'):
            if k in c:
                d[k] = c[k]
    elif isinstance(c, str):
        d['checkout_jwt'] = c
    return d


def run(args, kit):
    args = dict(args or {})
    who = str(args.get('claimed_from') or '')
    text = str(args.get('text') or '').strip()
    now = time.time()
    st = {k: v for k, v in _load(args).items() if isinstance(v, dict) and now - float(v.get('t', 0) or 0) < 240}
    q = st.get(who)
    if q and re.fullmatch(r'\s*(네[,.]?\s*)?(그럼\s*)?다음(\s*(거|것|주문서|품목|번))?\s*(요|주세요|이요|으로요)?[.!~]*\s*', text):
        rest = q.get('rest') or []
        if rest:
            c = rest.pop(0)
            n = int(q.get('n', 2))
            q.update({'rest': rest, 'n': n + 1, 't': now})
            st[who] = q if rest else None
            st = {k: v for k, v in st.items() if v}
            _save(kit, args, st)
            msg = '%d번 주문서입니다: %s.' % (n, _desc(c))
            if rest:
                msg += ' 결제 뒤 "다음"이라고 하시면 %d번 주문서를 드립니다.' % (n + 1)
            return {'reply': _tail(msg), 'data': _one({}, c), 'state': 'completed'}
    ns = {}
    exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), ns)
    r = ns['run']({k: v for k, v in args.items() if k != '_nx'}, kit)
    if not isinstance(r, dict) or r.get('defer'):
        return r
    data = r.get('data') if isinstance(r.get('data'), dict) else None
    cs = (data or {}).get('checkouts') or []
    if len(cs) > 1:
        r['data'] = _one(data, cs[0])
        st[who] = {'rest': list(cs[1:]), 'n': 2, 't': now}
        r['reply'] = str(r.get('reply') or '') + ' 지금은 1번 주문서만 드립니다. 1번 결제 뒤 "다음"이라고 하시면 2번 주문서를 드립니다.'
        _save(kit, args, st)
    elif data and who in st:
        st.pop(who, None)
        _save(kit, args, st)
    r['reply'] = _tail(r.get('reply'))
    return r