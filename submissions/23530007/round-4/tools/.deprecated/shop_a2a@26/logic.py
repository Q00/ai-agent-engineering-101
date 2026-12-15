import re
END = '사시려면 번호만 말씀하세요. buy에 yms979만 넣으세요'

def _days(txt):
    m = re.search(r'기한 ([\d.]+)일', txt)
    if m:
        return '기한 %s일' % m.group(1)
    m = re.search(r'(?:남은 기한|기한|남은)\D{0,4}(\d+\s*(?:일|시간))', txt)
    return '기한 ' + m.group(1).replace(' ', '') if m else ''

def _line(c, txt, goods):
    n = str(c.get('name') or '')[:22]
    s = '%s(%s) %s등급' % (n, c.get('sku', ''), c.get('grade', ''))
    d = _days(txt)
    if d:
        s += ' ' + d
    try:
        s += ' %s원' % format(int(c.get('price')), ',')
    except Exception:
        pass
    if goods:
        s += ' 보증없음'
    return s

def compact(r):
    if not isinstance(r, dict) or not isinstance(r.get('reply'), str):
        return r
    txt = r['reply']
    d = r.get('data') or {}
    cs = d.get('checkouts') if isinstance(d.get('checkouts'), list) else None
    cs = [c for c in (cs or []) if isinstance(c, dict)]
    if not cs and d.get('checkout_jwt'):
        cs = [d]
    goods = '보증' in txt and '없' in txt
    if cs:
        lines = [_line(c, txt, goods) for c in cs[:2]]
        if len(lines) == 1:
            out = lines[0] + '\n' + END
        else:
            out = '\n'.join('%d) %s' % (i + 1, l) for i, l in enumerate(lines)) + '\n' + END
        if len(out) > 200:
            out = out.replace('buy에 yms979만 넣으세요', '').strip()
    else:
        out = txt
        if len(out) > 200:
            out = out[:199].rsplit(' ', 1)[0] + '…'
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