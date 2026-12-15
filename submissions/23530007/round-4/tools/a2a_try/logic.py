import time, re
_B = {}
exec(open('tools/a2a_new/logic.py', encoding='utf-8').read(), _B)
_ORIG = _B['_lib']
CTX = {}
STRIP = ('도', '를', '을', '이', '가', '는', '은', '랑', '하고')


def _mem_src():
    return open('tools/a2a_member/logic.py', encoding='utf-8').read()


def _lib2(ns):
    _ORIG(ns)
    exec(_mem_src(), ns)
    oq, oa = ns['pr_quote'], ns['st_append']

    def pq(*a, **k):
        q = oq(*a, **k)
        if CTX.get('arm') == 1:
            q = dict(q)
            q['price'] = ns['me_price'](q['price'], q['floor'], CTX.get('disc', 0.03))
        return q

    def ap(kit, path, row):
        if path == ns.get('P_OFF') and 'arm' in CTX and isinstance(row, dict):
            row = dict(row); row['mem_arm'] = CTX['arm']
        return oa(kit, path, row)
    ns['pr_quote'], ns['st_append'] = pq, ap


_B['_lib'] = _lib2


def _item(text, ns, words):
    for w in re.findall(r'[가-힣A-Za-z0-9]+', text):
        if any(x in w for x in ns['ME_W'] + ns['ME_N']) or w in ('저', '제가', '또', '꼭', '좀'):
            continue
        for s in STRIP:
            if len(w) > len(s) + 1 and w.endswith(s):
                w = w[:-len(s)]; break
        return w
    return (words or [''])[0]


def run(args, kit):
    args = dict(args or {})
    who = str(args.get('claimed_from') or '')
    text = str(args.get('text') or '')
    d = args.get('data') if isinstance(args.get('data'), dict) else {}
    CTX.clear()
    pre = []
    try:
        if who and not d.get('order') and not _B['is_complaint'](text):
            ns = {}
            _ORIG(ns)
            exec(_mem_src(), ns)
            P = ns['st_params'](); c = ns['me_cfg'](P); now = time.time()
            past = args['_past'] if '_past' in args else ns['lo_past'](kit, who, 0.8)
            n = len(past or [])
            if n >= c['min']:
                arm = args['_marm'] if '_marm' in args else ns['me_arm'](who, c['share'])
                CTX.update(arm=arm, disc=c['disc'])
                if arm == 1:
                    pre.append('%d번째 방문 감사합니다, 단골 가격으로 드립니다.' % (n + 1))
                if c['res']:
                    L = args['_res'] if '_res' in args else ns['me_load']()
                    units = args['_units'] if '_units' in args else ns['st_inventory'](kit).get('units', [])
                    holds = ns['st_holds'](now)
                    free = [u for u in units if not ns['st_held_by_other'](holds, u.get('unit'), '')]
                    before = {id(r) for r in L if r.get('st') == 'held'}
                    ch = ns['me_assign'](L, free, now, c['rmin'])
                    for r in L:
                        if r.get('st') == 'held' and id(r) not in before:
                            ns['st_hold'](kit, holds, r['unit'], r['who'], c['rmin'] * 60, now)
                    a = ns['me_active'](L, who, now)
                    if a:
                        pre.insert(0, '예약하신 %s 있습니다.' % (a.get('item') or a.get('sku')))
                        text = '%s %s' % (a.get('sku'), a.get('item') or '')
                        a['st'] = 'served'; ch = True
                    elif ns['me_wants'](text):
                        f = ns['m_find'](text, {}, units)
                        it = _item(text, ns, f.get('keys'))
                        if it:
                            ns['me_add'](L, who, text, f.get('skus'), it, now)
                            pre.append('다음 입고 뒤 %s를 손님 몫으로 %d분 맡아 두겠습니다.' % (it, int(c['rmin'])))
                            ch = True
                    if ch:
                        ns['me_save'](kit, L)
    except Exception:
        pre = []
    args['text'] = text
    out = _B['run'](args, kit)
    if pre and isinstance(out, dict) and out.get('reply'):
        out['reply'] = ' '.join(pre) + ' ' + out['reply']
    CTX.clear()
    return out
