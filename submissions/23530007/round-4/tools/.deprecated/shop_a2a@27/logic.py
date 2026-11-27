import re, json, base64, time
END = '사시려면 번호만 말씀하세요. buy에 yms979만 넣으세요'
LN = re.compile(r'(\d+)번\s*(.+?)\s*\(SKU\s*(G[0-9a-fA-F]{8})\)\s*([ABC])등급[^\n]*?([\d,]+)원')
HEAD = ('비슷한', '맡겨', '찾으시는 건 지금 없지만')

def _exp(jwt):
    try:
        p = jwt.split('.')[1]
        p += '=' * (-len(p) % 4)
        o = json.loads(base64.urlsafe_b64decode(p))
        c = o.get('cert') or {}
        e = c['cert'].get('expires_at') if isinstance(c.get('cert'), dict) else None
        if e is None:
            e = c.get('expires_at')
        if isinstance(e, str) and not re.fullmatch(r'\d+(\.\d+)?', e.strip()):
            from datetime import datetime
            e = datetime.fromisoformat(e.strip().replace('Z', '+00:00')).timestamp()
        h = (float(e) - time.time()) / 3600
        if h <= 0:
            return ''
        return '%d시간' % int(h) if h < 48 else '%.1f일' % (h / 24)
    except Exception:
        return ''

def _nm(n):
    return re.sub(r'^\s*(\[[^\]]*\]\s*)+', '', str(n or '')).strip()

def _fmt(name, g, e, price, goods):
    p = [_nm(name), '%s등급' % g]
    if e:
        p.append('기한 ' + e)
    if price:
        p.append('%s원' % price)
    if goods:
        p.append('보증없음')
    return ' · '.join(p)

def compact(r):
    if not isinstance(r, dict) or not isinstance(r.get('reply'), str):
        return r
    txt = r['reply']
    d = r.get('data') or {}
    cs = d.get('checkouts') if isinstance(d.get('checkouts'), list) else []
    cs = [c for c in cs if isinstance(c, dict)]
    if d.get('checkout_jwt'):
        cs = cs + [d]
    jw = {}
    for c in cs:
        j = c.get('checkout_jwt') or c.get('jwt')
        if c.get('sku') and isinstance(j, str) and c['sku'] not in jw:
            jw[c['sku']] = j
    goods = '보증' in txt and '없' in txt
    rows = LN.findall(txt)
    head = []
    for l in txt.split('\n'):
        l = l.strip()
        if l and not LN.search(l) and (any(h in l for h in HEAD) or re.search(r'[ABC]등급은|등급 안내', l)):
            head.append(l[:90])
    head = head[:2]
    lines = []
    if rows:
        for i, (n, name, sku, g, price) in enumerate(rows[:2]):
            lines.append('%d) %s' % (i + 1, _fmt(name, g, _exp(jw.get(sku, '')), price, goods)))
        if len(rows) > 2:
            lines.append('나머지 %d개는 "다음"이라고만 하세요(먼저 결제 안 하셔도 됩니다)' % (len(rows) - 2))
    elif cs:
        for i, c in enumerate(cs[:2]):
            try:
                pr = format(int(c.get('price')), ',')
            except Exception:
                pr = ''
            j = c.get('checkout_jwt') or c.get('jwt') or ''
            lines.append('%d) %s' % (i + 1, _fmt(c.get('name'), c.get('grade', ''), _exp(j), pr, goods)))
    if not lines:
        out = txt
        if len(out) > 200:
            out = out[:199].rsplit(' ', 1)[0] + '…'
        r['reply'] = out[:200]
        return r
    for end, hd in ((END, head), ('사시려면 번호만 말씀하세요', head), ('사시려면 번호만 말씀하세요', [])):
        out = '\n'.join(hd + lines + [end])
        if len(out) <= 200:
            break
    if len(out) > 200:
        body = '\n'.join(lines)[:200 - 18].rstrip()
        out = body + '\n사시려면 번호만 말씀하세요'
    r['reply'] = out[:200]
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
