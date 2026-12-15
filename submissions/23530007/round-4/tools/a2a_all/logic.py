import json, re, time, base64
TAIL = 'buy에는 가게 이름 yms979만 넣고 주문서 내용을 옮겨 적지 마세요.'


def _ld(n):
    ns = {}
    exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
    return ns


def _b64(s):
    s += '=' * (-len(s) % 4)
    return json.loads(base64.urlsafe_b64decode(s.encode()).decode('utf-8'))


def _jw(c):
    if isinstance(c, str):
        return c
    if isinstance(c, dict):
        return c.get('checkout_jwt')
    return None


def _ok(kit, jwt):
    try:
        h, p, s = str(jwt).split('.')
        pl = _b64(p)
        if pl.get('shop') != kit.name or not s:
            return False
        h2, p2, s2 = kit.sign_jwt(pl, 'shop').split('.')
        return h2 == h and p2 == p
    except Exception:
        return False


def _clean(t):
    t = str(t or '')
    t = re.sub(r'모두 사시려면.*?넣어도 됩니다\.?', '', t, flags=re.S)
    t = re.sub(r'[^.\n]*buy에[^.\n]*\.?', '', t)
    t = re.sub(r'[^.\n]*"다음"[^.\n]*\.?', '', t)
    t = re.sub(r'[^.\n]*옮겨 적[^.\n]*\.?', '', t)
    t = re.sub(r'[ \t]{2,}', ' ', t)
    return re.sub(r'\n{2,}', '\n', t).strip()


def _fmt(kit, r):
    d = dict(r.get('data') or {})
    cs = d.get('checkouts') or ([d.get('checkout_jwt')] if d.get('checkout_jwt') else [])
    cs = [c for c in cs if _jw(c)]
    if not cs:
        return r
    good = [c for c in cs if _ok(kit, _jw(c))]
    if not good:
        return {'reply': '죄송합니다, 주문서 서명 확인이 되지 않았습니다. 찾으시는 물건을 한 번 더 말씀해 주시면 새로 만들어 드리겠습니다.', 'state': 'input_required'}
    d['checkouts'] = good
    f = good[0]
    if isinstance(f, dict):
        for k in ('checkout_jwt', 'sku', 'name', 'grade', 'price', 'list_price'):
            if k in f:
                d[k] = f[k]
    else:
        d['checkout_jwt'] = f
    lines = [_clean(r.get('reply'))]
    if len(good) < len(cs):
        lines.append('일부 주문서는 서명 확인이 안 되어 뺐습니다.')
    lines.append('주문서 %d장 (한 줄에 한 장, 서명 원본 그대로):' % len(good))
    lines += [_jw(c) for c in good]
    lines.append(TAIL)
    return {'reply': '\n'.join(x for x in lines if x), 'data': d, 'state': r.get('state') or 'completed'}


def run(args, kit):
    args = dict(args or {})
    who = str(args.get('claimed_from') or '')
    text = str(args.get('text') or '').strip()
    now = time.time()
    one = _ld('a2a_one')
    try:
        rr = one['_reissue'](args, kit, who, text, now)
        if rr:
            rr = _fmt(kit, rr)
            one['_remember'](kit, args, who, rr, now)
            return rr
    except Exception:
        pass
    r = one['_new'](args, kit)
    if not isinstance(r, dict) or r.get('defer') or not isinstance(r.get('data'), dict):
        return r
    r = _fmt(kit, r)
    try:
        one['_remember'](kit, args, who, r, now)
    except Exception:
        pass
    return r
