import re, os, json, time
from datetime import datetime
GREET = '안녕하세요, yms979 동네 식품가게입니다. 찾으시는 물건(예: 쌀 5kg, 계란, 김치, 두부)을 말씀해 주시면 등급·남은 기한·가격과 주문서를 바로 드립니다.'
BUSY = '죄송합니다, 잠시 확인이 늦었습니다. 찾으시는 물건을 한 번 더 말씀해 주세요.'
TAIL = 'buy에 가게 이름 yms979만 넣으세요'
JWT = re.compile(r'eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+')
NEXT = re.compile(r'\s*(네[,.]?\s*)?(그럼\s*)?다음(\s*(거|것|주문서|품목|번))?\s*(요|주세요|이요|으로요)?[.!~]*\s*')
COMPL = re.compile(r'고장|환불|불량|망가졌|깨졌|상했|부서졌|결제|서명|송금|거절|돈을|돈은')
NEG = re.compile(r'받았|샀|(구매|구입)\s*하지\s*않|사지\s*않|안\s*(사|살)|필요\s*없|아니어서|아니라|아니에요|아닙니다')
SPLIT = re.compile(r'[.!?\n]+|는데|지만|(?<=[가-힣])고\s')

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

def _units(kit, a):
    if getattr(kit, 'testing', False) and isinstance(a.get('_units'), list):
        return a['_units']
    ns = {}
    exec(open('tools/a2a_state/logic.py', encoding='utf-8').read(), ns)
    return ns['st_inventory'](kit).get('units', [])

def _focus(a, kit):
    t = a['text']
    if not t or COMPL.search(t):
        return
    parts = [p.strip() for p in SPLIT.split(t) if p and p.strip()]
    neg = [p for p in parts if NEG.search(p) and not re.search(r'[ABCabc]\s*(등급)?\s*(라|이라|는|은|도|라서)?\s*(안|못)\s*(사|살)', p)]
    if not neg:
        return
    pos = [p for p in parts if not NEG.search(p)]
    ns = {}
    exec(open('tools/a2a_match/logic.py', encoding='utf-8').read(), ns)
    units = _units(kit, a)
    r = ns['m_find'](' '.join(neg), {}, units)
    nu = [] if r.get('similar') else r.get('units', [])
    strip = set()
    for u in nu:
        strip |= ns['_words'](u)
        strip.add(str(u.get('sku')))
    p = ' '.join(pos)
    for w in sorted(strip, key=len, reverse=True):
        if w:
            p = p.replace(w, ' ')
    a['text'] = re.sub(r'\s+', ' ', p).strip()
    if nu:
        d = dict(a['data'])
        bad = {u.get('sku') for u in nu}
        for k in ('sku', 'acceptable', 'skus'):
            v = d.get(k)
            if isinstance(v, str) and v in bad:
                d.pop(k)
            elif isinstance(v, list):
                d[k] = [x for x in v if x not in bad]
        a['data'] = d

def _egg(t):
    if '계란' in t and not re.search(r'\d+\s*구', t):
        return re.sub(r'(날)?계란', '계란 20구', t, count=1)
    return t

def _ts(x):
    try:
        return float(x)
    except Exception:
        return datetime.fromisoformat(str(x).replace('Z', '+00:00')).timestamp()

def _note(r, kit, a):
    try:
        d = r.get('data') or {}
        if not d.get('checkout_jwt') and not d.get('checkouts'):
            return
        uid, sku = d.get('unit'), d.get('sku')
        if not sku and isinstance(d.get('checkouts'), list) and d['checkouts'] and isinstance(d['checkouts'][0], dict):
            uid, sku = d['checkouts'][0].get('unit'), d['checkouts'][0].get('sku')
        us = _units(kit, a)
        u = next((x for x in us if uid and x.get('unit') == uid), None) or next((x for x in us if x.get('sku') == sku), None)
        if not u or u.get('kind') == 'goods' or not u.get('expires_at'):
            return
        days = max(0.0, (_ts(u['expires_at']) - time.time()) / 86400)
        r['reply'] = str(r.get('reply') or '') + ' (식품 등급은 인증서의 남은 기한 기준입니다: 기한 %.1f일)' % days
    except Exception:
        pass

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
            for u in _units(kit, a):
                gm[u.get('unit')] = u.get('grade')
        except Exception:
            pass
        for i, d in idx:
            d['q'] = a.get('_orig', a['text'])[:120]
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
        try:
            _focus(a, kit)
        except Exception:
            a['text'] = a['_orig']
        if a.get('_focus_only') and getattr(kit, 'testing', False):
            return {'text': a['text']}
        if not a['text'].strip() and not a['data']:
            return {'reply': '잘 받으셨다니 다행입니다. 더 필요한 물건을 말씀해 주시면 등급·기한·가격과 주문서를 바로 드리겠습니다.', 'state': 'input_required'}
        a['text'] = _egg(a['text'])
    for n in ('a2a_one', 'a2a_new'):
        ns = {}
        try:
            exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
            b = {k: v for k, v in a.items() if not k.startswith('_')}
            r = ns['run'](b, kit)
            if isinstance(r, dict) and r.get('defer') is True:
                return {'defer': True}
            if isinstance(r, dict) and isinstance(r.get('reply'), str) and r.get('reply'):
                if 'data' in r and not isinstance(r.get('data'), dict):
                    r.pop('data', None)
                if is_next and not (r.get('data') or {}).get('checkout_jwt'):
                    r = {'reply': '드릴 다음 주문서가 남아 있지 않습니다. 더 필요한 물건을 말씀해 주시면 바로 드리겠습니다.', 'state': 'input_required'}
                if r.get('state') not in ('input_required', 'completed', 'rejected'):
                    r['state'] = 'input_required'
                _note(r, kit, a)
                return _clean(r)
        except Exception:
            continue
    return {'reply': BUSY + ' ' + TAIL + '.', 'state': 'input_required'}

def run(args, kit):
    try:
        a = _norm(args)
        a['_orig'] = a['text']
    except Exception:
        return {'reply': GREET, 'state': 'input_required'}
    t0 = time.time()
    r = _run(a, kit)
    _fix(kit, a, t0)
    return r
