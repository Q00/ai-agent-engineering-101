import re, json, base64, time
END = '결제는 buy에 가게 이름 yms979만 적으시면 방금 드린 결제서로 바로 됩니다. 결제서 글자는 옮겨 적지 않으셔도 돼요.'
END2 = '결제는 buy에 가게 이름 yms979만 적으시면 방금 드린 결제서로 바로 됩니다. 결제서 글자는 옮겨 적지 않으셔도 돼요.'
LN = re.compile(r'(\d+)번\s*(.+?)\s*\(SKU\s*(G[0-9a-fA-F]{8})\)\s*([ABC])등급[^\n]*?([\d,]+)원')
LE = re.compile(r'기한\s*([\d.]+)\s*(일|시간)')
HEAD = ('비슷한', '맡겨', '찾으시는 건 지금 없지만', '지금 없습니다', '지금 없어요')
QH = re.compile(r'"다음"이라고\s*(만\s*)?하시면')
MS = re.compile(r'(?m)^\s*([^\n:,.]{1,14}?)\s*:\s*지금 없음')
QL = '"다음"이라고 하시면 다음 주문서를 드려요.'

def _exp(jwt):
    try:
        p = jwt.split('.')[1]
        p += '=' * (-len(p) % 4)
        o = json.loads(base64.urlsafe_b64decode(p))
        c = o.get('cert') or {}
        e = c['cert'].get('expires_at') if isinstance(c.get('cert'), dict) else None
        if e is None:
            e = c.get('expires_at')
        if e is None:
            try:
                _iv = json.load(open('state/a2a_inv.json', encoding='utf-8')).get('inv', {})
                for _u in _iv.get('units', []):
                    if _u.get('unit') == o.get('unit'):
                        e = _u.get('expires_at')
                        break
            except Exception:
                pass
        if isinstance(e, str) and not re.fullmatch(r'\d+(\.\d+)?', e.strip()):
            from datetime import datetime
            e = datetime.fromisoformat(e.strip().replace('Z', '+00:00')).timestamp()
        h = (float(e) - time.time()) / 3600
        if h <= 0:
            return ''
        from datetime import datetime, timedelta
        k = datetime.utcfromtimestamp(float(e)) + timedelta(hours=9)
        rem = ('약 %d분 남음' % max(1, int(h * 60))) if h < 1 else ('약 %d시간 남음' % int(h))
        return '%d월 %d일 %d시까지(%s)' % (k.month, k.day, k.hour, rem)
    except Exception:
        return ''

def _lexp(l):
    m = LE.search(l)
    return m.group(1) + m.group(2) if m else ''

def _nm(n, cap=0):
    s = str(n or '').strip()
    pre = ''
    if s.startswith('(비슷한 것)'):
        pre, s = '(비슷한 것) ', s[len('(비슷한 것)'):]
    s = re.sub(r'^\s*(\[[^\]]*\]\s*)+', '', s).strip()
    if cap and len(s) > cap:
        s = s[:cap].rstrip() + '…'
    return pre + s

def _fmt(name, g, e, price, goods, cap=0, sku=''):
    p = [_nm(name, cap), '%s등급' % g]
    if e:
        p.append('기한 ' + e)
    if price:
        p.append('%s원' % price)
    gn = _gns(sku)
    wh = _whs(sku)
    if gn:
        p.append(gn)
    elif wh:
        p.append('%d시간 보증' % wh)
    elif goods:
        p.append('보증없음')
    return ' · '.join(p)

def _miss(txt, head):
    hs = ' '.join(head)
    ws = []
    for w in MS.findall(txt):
        w = w.strip()
        if w and w not in ws and (w + '는') not in hs and (w + '은') not in hs:
            ws.append(w)
    return ('죄송해요, %s는 지금 저희 가게에 없어요.' % '·'.join(ws[:4])) if ws else ''

def compact(r):
    if not isinstance(r, dict) or not isinstance(r.get('reply'), str):
        return r
    txt = r['reply']
    d = r.get('data') or {}
    cs = d.get('checkouts') if isinstance(d.get('checkouts'), list) else []
    cs = [c for c in cs if isinstance(c, dict)]
    if not cs and d.get('checkout_jwt'):
        cs = [d]
    goods = '보증' in txt and '없' in txt
    sim = '(비슷한 것)' in txt  # p_sim
    rows = [(m.groups(), m.group(0)) for m in LN.finditer(txt)]
    head = []
    for l in txt.split('\n'):
        l = l.strip()
        if l and not l.startswith('(비슷한 것)') and not LN.search(l) and not QH.search(l) and not MS.search(l) and (any(h in l for h in HEAD) or re.search(r'[ABC]등급은|등급 안내', l)):
            head.append(l[:90])
    head = head[:2]
    ml = _miss(txt, head)
    if '지난번' not in txt and (rows or cs):
        head = ['안녕하세요, 찾아 주셔서 감사해요!'] + head
    if ml:
        head = [ml] + head[:1]
    def mk(cap):
        ls = []
        if rows:
            for i, ((n, name, sku, g, price), whole) in enumerate(rows[:4]):
                ls.append('%d) %s' % (i + 1, _fmt(name, g, _rexp(cs, i, sku, whole), price, goods, cap, sku)))
            if QH.search(txt):
                ls.append(QL)
            elif len(rows) >= 2 and len(cs) >= len(rows):
                ls.append('주문서 %d개를 함께 드렸습니다.' % len(cs))
        elif cs:
            for i, c in enumerate(cs[:4]):
                try:
                    pr = format(int(c.get('price')), ',')
                except Exception:
                    pr = ''
                j = c.get('checkout_jwt') or c.get('jwt') or ''
                ls.append('%d) %s' % (i + 1, _fmt(('(비슷한 것) ' if sim else '') + str(c.get('name') or ''), c.get('grade', ''), _exp(j), pr, goods, cap, str(c.get('item') or c.get('sku') or ''))))
        return ls
    lines = mk(0)
    if not lines:
        out = txt
        try:
            out = re.sub(r'\s*\(?buy에[^\n]*$', '', out).strip()
            m0 = re.match(r'아쉽게도 (.+?)는 지금 없어요', out)
            nm0 = json.load(open('state/reply_dict.json', encoding='utf-8')).get('not_in_market_words') or []
            if m0 and any(w and w in m0.group(1) for w in nm0):
                out = '아쉽게도 %s는 이 시장에서 파는 가게가 없어요.' % m0.group(1)
        except Exception:
            pass
        if len(out) > 250:
            out = out[:249].rsplit(' ', 1)[0] + '…'
        r['reply'] = out[:250]
        return r
    out = None
    for cap, end, hd in ((0, END, head), (0, END2, head), (0, END2, head[:1]), (22, END2, head[:1]), (14, END2, head[:1]), (14, END2, [])):
        o = '\n'.join(hd + mk(cap) + [end])
        if len(o) <= 250:
            out = o
            break
    if out is None:
        body = '\n'.join(mk(14))[:250 - 40].rstrip()
        out = body + '\n' + END2
    r['reply'] = out[:250]
    return r

def run(args, kit):
    if isinstance(args, dict) and isinstance(args.get('_compact_test'), dict):
        return compact(args['_compact_test'])
    ns = {}
    exec(open('state/shop_a2a_v9.py', encoding='utf-8').read(), ns)
    r = ns['run'](args, kit)
    try:
        if isinstance(r, dict) and not r.get('defer'):
            r = compact(r)
    except Exception:
        pass
    return r

_compact0 = compact
def compact(r):
    try:
        txt = r.get('reply') if isinstance(r, dict) else None
        dl = ''
        if isinstance(txt, str):
            for l in txt.split('\n'):
                if l.strip().startswith('(떨이)'):
                    dl = l.strip()[:90]
    except Exception:
        dl = ''
    r = _compact0(r)
    try:
        if dl and isinstance(r, dict) and isinstance(r.get('reply'), str) and '(떨이)' not in r['reply']:
            ls = r['reply'].split('\n')
            ls = ls[:-1] + [dl] + ls[-1:] if len(ls) > 1 else ls + [dl]
            while len('\n'.join(ls)) > 250:
                k = [i for i, l in enumerate(ls) if not re.match(r'\d\)', l) and l != dl and i < len(ls) - 1]
                if not k: break
                ls.pop(k[0])
            o = '\n'.join(ls)
            r['reply'] = o[:250]
    except Exception:
        pass
    return r


def _whs(sku):
    try:
        import json as _j
        w = _j.load(open('ops/params.json', encoding='utf-8')).get('warranty_sku') or {}
        v = w.get(str(sku)) if isinstance(w, dict) else None
        if isinstance(v, dict):
            v = v.get('hours')
        return int(v or 0)
    except Exception:
        return 0


def _gns(sku):
    try:
        import json as _j
        w = _j.load(open('ops/params.json', encoding='utf-8')).get('goods_note') or {}
        v = w.get(str(sku)) if isinstance(w, dict) else None
        return v.strip() if isinstance(v, str) else ''
    except Exception:
        return ''


GA_NOTE = '[가전 안내] 결제서에 적힌 금액이 전부이고, 배송·설치비 같은 추가 비용은 없습니다. 보증: 결제 후 72시간 안에 시장에 고장 기록이 올라오면 1회 환불해 드립니다. 단순 변심 반품은 받지 않습니다. 등급(A/B)은 위에 적힌 그대로입니다. 설치는 상품명에 적힌 대로입니다(냉장고: 삼성 무료설치 상품, TV: 기사방문설치).'
GA_W = ('냉장고', '건조기', '티비', '청소기', '밥솥', '전자레인지', '매트리스')
def _ga_skus():
    try:
        w = json.load(open('ops/params.json', encoding='utf-8')).get('warranty_sku')
        return [str(k) for k in (w.keys() if isinstance(w, dict) else (w or []))]
    except Exception:
        return []
def _ga_hit(text, data, skus):
    t = str(text or '')
    if any(w in t for w in GA_W) or 'tv' in t.lower():
        return True
    ds = json.dumps(data, ensure_ascii=False) if data else ''
    return any(s and (s in t or s in ds) for s in skus)
_RUN_PRE_GA = run
def run(args, kit):
    r = _RUN_PRE_GA(args, kit)
    try:
        if isinstance(r, dict) and not r.get('defer') and r.get('reply') and '[가전 안내]' not in str(r['reply']):
            a = args if isinstance(args, dict) else {}
            if _ga_hit(a.get('text'), r.get('data'), _ga_skus()):
                r = dict(r, reply=str(r['reply']).rstrip() + chr(10) + GA_NOTE)
    except Exception:
        pass
    return r


def _oc_on():
    try:
        v = json.load(open('ops/params.json', encoding='utf-8')).get('reply') or {}
        return v.get('one_checkout') is True
    except Exception:
        return False

def _oc_apply(args, r, on=None):
    if on is None:
        on = _oc_on()
    if not on or not isinstance(r, dict) or r.get('defer'):
        return r
    d = r.get('data')
    cs = d.get('checkouts') if isinstance(d, dict) else None
    if not isinstance(cs, list):
        return r
    cs = [c for c in cs if isinstance(c, dict)]
    if len(cs) < 2:
        return r
    t = str((args or {}).get('text') or '')
    m = re.search(r'(\d)\s*번', t)
    i = int(m.group(1)) - 1 if m else 0
    if i < 0 or i >= len(cs):
        i = 0
    c = cs[i]
    d2 = dict(d)
    d2.update(c)
    d2['checkouts'] = [c]
    ls = [l for l in str(r.get('reply') or '').split(chr(10)) if not re.search(r'주문서 \d+개를 함께', l)]
    ls.append('%d번 결제서입니다. 다른 번호를 말씀하시면 그 상품 결제서를 드릴게요.' % (i + 1))
    return dict(r, data=d2, reply=chr(10).join(ls))

_RUN_PRE_OC = run
def run(args, kit):
    r = _RUN_PRE_OC(args, kit)
    try:
        r = _oc_apply(args, r)
    except Exception:
        pass
    return r


def _rexp(cs, i, sku, whole):
    try:
        if i < len(cs) and str(cs[i].get('item') or cs[i].get('sku') or '') == str(sku):
            e0 = _exp(cs[i].get('checkout_jwt') or cs[i].get('jwt') or '')
            if e0:
                return e0
        for c in cs:
            if str(c.get('item') or c.get('sku') or '') == str(sku):
                e = _exp(c.get('checkout_jwt') or c.get('jwt') or '')
                if e:
                    return e
    except Exception:
        pass
    try:
        _iv = json.load(open('state/a2a_inv.json', encoding='utf-8')).get('inv', {})
        _es = [float(u.get('expires_at')) for u in _iv.get('units', []) if str(u.get('sku')) == str(sku) and (not GRW(whole) or str(u.get('grade')) == GRW(whole)) and isinstance(u.get('expires_at'), (int, float)) and u.get('expires_at') > time.time()]
        if _es:
            from datetime import datetime, timedelta
            e = min(_es); h = (e - time.time()) / 3600
            k = datetime.utcfromtimestamp(e) + timedelta(hours=9)
            rem = ('약 %d분 남음' % max(1, int(h * 60))) if h < 1 else ('약 %d시간 남음' % int(h))
            return '%d월 %d일 %d시까지(%s)' % (k.month, k.day, k.hour, rem)
    except Exception:
        pass
    return _lexp(whole)


def GRW(w):
    m = re.search(r'([ABC])등급', str(w or ''))
    return m.group(1) if m else ''
