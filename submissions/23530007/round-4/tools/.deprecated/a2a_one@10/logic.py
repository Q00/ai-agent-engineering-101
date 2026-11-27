import json, os, time, re
NX = 'state/a2a_next.json'
LAST = 'state/a2a_last.json'
TAIL = 'buy에 가게 이름 yms979만 넣으세요(주문서를 옮겨 적지 마세요).'
FAIL = re.compile(r'(결제(가|는|이)?\s*(안\s*(됐|되|돼)|실패|거절|오류)|실패했|실패됐|거절됐|거절되었|오류가|에러|서명\s*검증\s*실패|tx\s*not\s*found|rejected|declined|failed)', re.I)
SAFE = re.compile(r'(결제(는|를)?\s*(하지\s*않|안\s*했)|결제하지\s*않|검증\s*부탁|다른\s*(가게|상점|곳)|타\s*가게)')
NEG = re.compile(r'(송금|이체|돈|출금)(은|는|이|도|가)?\s*(안|못|하지\s*않|되지\s*않|나가지\s*않)\S*')
NOGO = re.compile(r'(환불|보냈|송금|이체|돈만|돈은|못\s*받|받지\s*못|안\s*왔|0x[0-9a-fA-F]{64}|고장|불량|망가졌|깨졌|상했)')
SKU = re.compile(r'G[0-9a-f]{8}')
SPLIT = re.compile(r'\s*(?:,|·|\+|/)\s*|(?:이랑|랑|하고|그리고|및|와|과|이나)\s+')
SYN = {'달걀': '계란'}
FOOD = set(('쌀 현미 잡곡 보리 라면 국수 우동 냉면 만두 우유 두유 계란 요거트 요구르트 치즈 버터 사과 배 감귤 귤 바나나 딸기 포도 망고 수박 참외 키위 오렌지 레몬 '
  '토마토 복숭아 대파 쪽파 파 양파 마늘 감자 고구마 당근 배추 무 오이 호박 애호박 상추 깻잎 시금치 콩나물 숙주 부추 버섯 브로콜리 쌈채소 양배추 고추 '
  '김치 깍두기 총각김치 두부 고등어 가자미 갈치 연어 오징어 새우 조기 명태 동태 참치 소고기 돼지고기 닭고기 삼겹살 햄 소시지 어묵 미역 다시마 멸치 '
  '빵 과자 커피 녹차 보리차 둥굴레차 생수 주스 콜라 사이다 식용유 간장 된장 고추장 참기름 설탕 소금 휴지 세제 샴푸 치약 비누 취나물 원두 광어').split())
PART = re.compile(r'(이랑|랑|이요|이나|은|는|이|가|을|를|도|만|요|와|과|로|으로)$')
RCPT = re.compile(r'(영수증|서명된|결제)')
EXCL = re.compile(r'[가-힣]+\s*(빼고|말고|제외하고|제외|없이)')
JWT = re.compile(r'eyJ[A-Za-z0-9_\-]+(\.[A-Za-z0-9_\-]+){0,2}')
NEXT = re.compile(r'\s*(네[,.]?\s*)?(그럼\s*)?다음(\s*(거|것|주문서|품목|번))?\s*(요|주세요|이요|으로요)?[.!~]*\s*')


def _norm(t):
    t = str(t or '')
    codes = SKU.findall(t)
    if codes:
        rest = [w for w in re.findall(r'[가-힣]+', SKU.sub(' ', t)) if w in FOOD or PART.sub('', w) in FOOD]
        return ', '.join(list(dict.fromkeys(codes)) + rest) + ' 주세요'
    ss = [s for s in re.split(r'(?<=[.?!])\s+', t) if s.strip()]
    keep = [s for s in ss if not RCPT.search(s)]
    if keep and len(keep) < len(ss):
        t = ' '.join(keep)
    t = re.sub(r'각각\s*|하나씩(이요)?', ' ', t)
    ls = []
    for l in t.split('\n'):
        l = re.sub(r'^\s*(?:[-•*]|\d+[.)])\s*', '', l)
        l = re.sub(r'^[^:\n]{0,15}목록\s*:?\s*', '', l).strip()
        if l and not l.endswith(':'):
            ls.append(l)
    t = ', '.join(ls)
    t = re.sub(r'\s*[/·+]\s*', ', ', t)
    t = re.sub(r'\s+및\s+', ', ', t)
    return re.sub(r'\s{2,}', ' ', t).strip()


def is_fail(text, had=True):
    t = str(text or '')
    if not had or not FAIL.search(t) or SAFE.search(t):
        return False
    return not NOGO.search(NEG.sub(' ', t))


def _missing(text, reply, cs):
    seen = str(reply or '') + ' '.join(str(c.get('name', '')) for c in cs if isinstance(c, dict))
    out = []
    for p in SPLIT.split(EXCL.sub(' ', str(text or ''))):
        for tok in str(p or '').split():
            w = re.sub(r'[^가-힣]', '', tok)
            if w not in FOOD:
                w = PART.sub('', w)
            w = SYN.get(w, w)
            if w in FOOD and w[:2] not in seen and w not in out:
                out.append(w)
    return out[:3]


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
    t = JWT.sub('', t)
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


def _hint(n):
    return ' 나머지 %d개 주문서는 "다음"이라고 하시면 하나씩 드립니다(먼저 결제 안 하셔도 됩니다).' % n


def _new(args, kit):
    ns = {}
    exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), ns)
    return ns['run']({k: v for k, v in args.items() if k not in ('_nx', '_last')}, kit)


def _reissue(args, kit, who, text, now):
    last = _jl(LAST, args, '_last')
    e = last.get(who) if isinstance(last.get(who), dict) else {}
    sku = e.get('sku') if now - float(e.get('t', 0) or 0) < 3600 else None
    if not sku or not is_fail(text, True):
        return None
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
    if '_norm_test' in args:
        return {'text': _norm(args['_norm_test'])}
    if '_miss_test' in args:
        m = args['_miss_test']
        return {'miss': _missing(_norm(m.get('text')), m.get('reply'), [])}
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
    try:
        nt = _norm(text) or text
    except Exception:
        nt = text
    st = {k: v for k, v in _jl(NX, args, '_nx').items() if isinstance(v, dict) and now - float(v.get('t', 0) or 0) < 240}
    q = st.get(who)
    if q and NEXT.fullmatch(text):
        rest = [c for c in (q.get('rest') or []) if c]
        if rest:
            c, rest = rest[0], rest[1:]
            n = int(q.get('n', 2) or 2)
            if rest:
                st[who] = {'rest': rest, 'n': n + 1, 't': now}
            else:
                st.pop(who, None)
            _js(kit, args, '_nx', NX, st)
            msg = '%d번 주문서입니다: %s.' % (n, _desc(c))
            if rest:
                msg += _hint(len(rest))
            r = {'reply': _tail(msg), 'data': _one({}, c), 'state': 'completed'}
            _remember(kit, args, who, r, now)
            return r
    a = dict(args); a['text'] = nt
    r = _new(a, kit)
    if not isinstance(r, dict) or r.get('defer'):
        return r
    data = r.get('data') if isinstance(r.get('data'), dict) else None
    cs = [c for c in ((data or {}).get('checkouts') or []) if c]
    if len(cs) > 1:
        r['data'] = _one(data, cs[0])
        st[who] = {'rest': list(cs[1:]), 'n': 2, 't': now}
        _js(kit, args, '_nx', NX, st)
        r['reply'] = JWT.sub('', str(r.get('reply') or '')) + ' 지금 드린 주문서는 1번(%s)입니다.' % _desc(cs[0]) + _hint(len(cs) - 1)
    elif data:
        if cs:
            r['data'] = _one(data, cs[0])
        if who in st:
            st.pop(who, None)
            _js(kit, args, '_nx', NX, st)
    if data:
        try:
            miss = _missing(nt, r.get('reply'), cs)
            if miss:
                r['reply'] = '%s는 지금 없습니다. 찾으시는 건 지금 없지만 나머지는 아래에 있습니다. ' % '·'.join(miss) + str(r.get('reply') or '')
        except Exception:
            pass
    r['reply'] = _tail(r.get('reply'))
    _remember(kit, args, who, r, now)
    return r
