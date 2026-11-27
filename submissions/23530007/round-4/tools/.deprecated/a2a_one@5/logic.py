import json, os, time, re
NX = 'state/a2a_next.json'
LAST = 'state/a2a_last.json'
TAIL = 'buy에 가게 이름 yms979만 넣으세요(주문서를 옮겨 적지 마세요).'
FAIL = re.compile(r'(거절|불일치|검증|서명이\s*아니|서명\s*아님|서명이\s*(다르|틀리|안\s*맞)|결제(를|가|는)?\s*(하지\s*않았|하지\s*못했|못\s*했|안\s*(했|됐|되|돼))|결제\s*안\s*했|실패했|실패됐|실패하|오류|에러|RuntimeError|rejected|declined|failed|invalid|mismatch)', re.I)
TOPIC = re.compile(r'(checkout|체크아웃|결제|주문서|서명|buy|jwt)', re.I)
NEG = re.compile(r'(송금|이체|돈|출금)(은|는|이|도|가)?\s*(안|못|하지\s*않|되지\s*않|나가지\s*않)\S*')
NOGO = re.compile(r'(환불|보냈|송금|이체|돈만|돈은|못\s*받|받지\s*못|안\s*왔|0x[0-9a-fA-F]{64}|고장|불량|망가졌|깨졌|상했)')
SKU = re.compile(r'G[0-9a-f]{8}')


def is_fail(text):
    t = str(text or '')
    if not (FAIL.search(t) and TOPIC.search(t)):
        return False
    return not NOGO.search(NEG.sub(' ', t))


def _jl(path, args, key):
    if key in args:
        return args[key]
    try:
        d = json.load(open(path, encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _js(kit, args, key, path, d):
    if key in args:
        args[key].clear(); args[key].update(d)
        return
    if getattr(kit, 'testing', False):
        return
    try:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, path)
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


def _new(args, kit):
    ns = {}
    exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), ns)
    return ns['run']({k: v for k, v in args.items() if k not in ('_nx', '_last')}, kit)


def _reissue(args, kit, who, text, now):
    if not is_fail(text):
        return None
    last = _jl(LAST, args, '_last')
    e = last.get(who) if isinstance(last.get(who), dict) else {}
    sku = e.get('sku') if now - float(e.get('t', 0) or 0) < 3600 else None
    if not sku:
        dd = args.get('data') if isinstance(args.get('data'), dict) else {}
        m = SKU.search(text) or SKU.search(json.dumps(dd, ensure_ascii=False))
        sku = m.group(0) if m else None
    if not sku:
        return {'reply': '결제가 안 되셨다니 죄송합니다. 어떤 물건이었는지 품목이나 SKU를 말씀해 주시면 새 주문서를 바로 드리겠습니다.', 'state': 'input_required'}
    a = dict(args); a['text'] = '%s 1개 주세요' % sku; a['data'] = {'sku': sku}
    r = _new(a, kit)
    d = r.get('data') if isinstance(r, dict) and isinstance(r.get('data'), dict) else None
    if not d:
        return {'reply': '결제가 안 되셨다니 죄송합니다. 그 물건(%s)은 지금 다 나갔습니다. 다른 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.' % sku, 'state': 'input_required'}
    cs = d.get('checkouts') or []
    c = cs[0] if cs and isinstance(cs[0], dict) else d
    d = _one(d, c) if cs else d
    msg = '같은 물건 주문서를 새로 드립니다: %s. buy에 가게 이름 yms979만 넣어 주세요. 주문서 글자를 옮겨 적으면 서명이 깨집니다.' % _desc(c)
    return {'reply': msg, 'data': d, 'state': 'completed'}


def _remember(kit, args, who, r, now):
    d = r.get('data') if isinstance(r, dict) and isinstance(r.get('data'), dict) else None
    if not d or not d.get('sku') or not who:
        return
    last = {k: v for k, v in _jl(LAST, args, '_last').items() if isinstance(v, dict) and now - float(v.get('t', 0) or 0) < 3600}
    last[who] = {'sku': d.get('sku'), 't': now}
    _js(kit, args, '_last', LAST, last)


def run(args, kit):
    args = dict(args or {})
    who = str(args.get('claimed_from') or '')
    text = str(args.get('text') or '').strip()
    now = time.time()
    try:
        rr = _reissue(args, kit, who, text, now)
        if rr:
            _remember(kit, args, who, rr, now)
            return rr
    except Exception:
        pass
    st = {k: v for k, v in _jl(NX, args, '_nx').items() if isinstance(v, dict) and now - float(v.get('t', 0) or 0) < 240}
    q = st.get(who)
    if q and re.fullmatch(r'\s*(네[,.]?\s*)?(그럼\s*)?다음(\s*(거|것|주문서|품목|번))?\s*(요|주세요|이요|으로요)?[.!~]*\s*', text):
        rest = q.get('rest') or []
        if rest:
            c = rest.pop(0)
            n = int(q.get('n', 2))
            q.update({'rest': rest, 'n': n + 1, 't': now})
            st[who] = q if rest else None
            st = {k: v for k, v in st.items() if v}
            _js(kit, args, '_nx', NX, st)
            msg = '%d번 주문서입니다: %s.' % (n, _desc(c))
            if rest:
                msg += ' 결제 뒤 "다음"이라고 하시면 %d번 주문서를 드립니다.' % (n + 1)
            r = {'reply': _tail(msg), 'data': _one({}, c), 'state': 'completed'}
            _remember(kit, args, who, r, now)
            return r
    r = _new(args, kit)
    if not isinstance(r, dict) or r.get('defer'):
        return r
    data = r.get('data') if isinstance(r.get('data'), dict) else None
    cs = (data or {}).get('checkouts') or []
    if len(cs) > 1:
        r['data'] = _one(data, cs[0])
        st[who] = {'rest': list(cs[1:]), 'n': 2, 't': now}
        r['reply'] = str(r.get('reply') or '') + ' 지금은 1번 주문서만 드립니다. 1번 결제 뒤 "다음"이라고 하시면 2번 주문서를 드립니다.'
        _js(kit, args, '_nx', NX, st)
    elif data and who in st:
        st.pop(who, None)
        _js(kit, args, '_nx', NX, st)
    r['reply'] = _tail(r.get('reply'))
    _remember(kit, args, who, r, now)
    return r
