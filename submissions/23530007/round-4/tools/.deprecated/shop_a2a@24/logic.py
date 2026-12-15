import re, os, json, time
GREET = '안녕하세요, yms979 동네 식품가게입니다. 찾으시는 물건(예: 쌀 5kg, 계란, 김치, 두부)을 말씀해 주시면 등급·남은 기한·가격과 주문서를 바로 드립니다.'
BUSY = '죄송합니다, 잠시 확인이 늦었습니다. 찾으시는 물건을 한 번 더 말씀해 주세요.'
TAIL = 'buy에 가게 이름 yms979만 넣으세요'
JWT = re.compile(r'eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+')
NEXT = re.compile(r'\s*(네[,.]?\s*)?(그럼\s*)?다음(\s*(거|것|주문서|품목|번))?\s*(요|주세요|이요|으로요)?[.!~]*\s*')

def _norm(args):
    if not isinstance(args, dict):
        args = {'text': '' if args is None else str(args)}
    a = dict(args)
    t = a.get('text')
    a['text'] = t if isinstance(t, str) else ('' if t is None else str(t))
    if not isinstance(a.get('data'), dict):
        a['data'] = {}
    h = a.get('history')
    a['history'] = [x for x in h if isinstance(x, dict)] if isinstance(h, list) else []
    c = a.get('claimed_from')
    a['claimed_from'] = c if isinstance(c, str) else ('' if c is None else str(c))
    return a

def _egg(t):
    if '계란' in t and not re.search(r'\d+\s*구', t):
        return re.sub(r'(날)?계란', '계란 20구', t, count=1)
    return t

def _clean(r):
    t = JWT.sub('', str(r.get('reply') or ''))
    t = re.sub(r'[ \t]+\n', '\n', t)
    t = re.sub(r'\n{2,}', '\n', t).strip()
    if TAIL not in t:
        t = (t + ' ' + TAIL + '.').strip()
    r['reply'] = t
    return r

def _fix(kit, a, t0):
    try:
        if getattr(kit, 'testing', False):
            return
        p = 'state/offers.jsonl'
        lines = open(p, encoding='utf-8').read().split('\n')
        n = len(lines)
        idx = []
        for i in range(max(0, n - 40), n):
            try:
                d = json.loads(lines[i])
            except Exception:
                continue
            if isinstance(d, dict) and 'q' not in d and d.get('who') == a['claimed_from'] and float(d.get('t') or 0) >= t0 - 1:
                idx.append((i, d))
        if not idx:
            return
        gm = {}
        try:
            ns = {}
            exec(open('tools/a2a_state/logic.py', encoding='utf-8').read(), ns)
            for u in ns['st_inventory'](kit).get('units', []):
                gm[u.get('unit')] = u.get('grade')
        except Exception:
            pass
        for i, d in idx:
            d['q'] = a['text'][:120]
            d['grade'] = gm.get(d.get('unit')) or d.get('grade') or ''
            lines[i] = json.dumps(d, ensure_ascii=False)
        tmp = p + '.tmp'
        open(tmp, 'w', encoding='utf-8').write('\n'.join(lines))
        os.replace(tmp, p)
    except Exception:
        pass

def _run(a, kit):
    if not a['text'].strip() and not a['data']:
        return {'reply': GREET, 'state': 'input_required'}
    is_next = bool(NEXT.fullmatch(a['text']))
    if not is_next:
        a['text'] = _egg(a['text'])
    for n in ('a2a_one', 'a2a_new'):
        ns = {}
        try:
            exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
            r = ns['run'](dict(a), kit)
            if isinstance(r, dict) and r.get('defer') is True:
                return {'defer': True}
            if isinstance(r, dict) and isinstance(r.get('reply'), str) and r.get('reply'):
                if 'data' in r and not isinstance(r.get('data'), dict):
                    r.pop('data', None)
                if is_next and not (r.get('data') or {}).get('checkout_jwt'):
                    r = {'reply': '드릴 다음 주문서가 남아 있지 않습니다. 더 필요한 물건을 말씀해 주시면 바로 드리겠습니다.', 'state': 'input_required'}
                if r.get('state') not in ('input_required', 'completed', 'rejected'):
                    r['state'] = 'input_required'
                return _clean(r)
        except Exception:
            continue
    return {'reply': BUSY + ' ' + TAIL + '.', 'state': 'input_required'}

def run(args, kit):
    try:
        a = _norm(args)
    except Exception:
        return {'reply': GREET, 'state': 'input_required'}
    t0 = time.time()
    r = _run(a, kit)
    _fix(kit, a, t0)
    return r
