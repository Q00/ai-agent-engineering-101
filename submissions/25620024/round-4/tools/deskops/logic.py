import json, re, time, os, io, math, datetime, fcntl, httpx
_M_deskops = True
globals().setdefault('TESTING', [False])
NOT_CARRIED_LINE = '세제·치약·칫솔·과자는 시장 도매 목록에 없어 취급하지 않습니다.'


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())
_need('words', 'shelf', 'townday', 'sales', 'leads', 'carenotes')
FOCUS = ('쌀', '계란', '김치', '나물')   # owner 11-27: the four that made money lead every post
LAST_RESTOCK = []
LAST_META = {}
def last_post_record():
    """The last timer post's lots and A/B SKUs, and the SKUs a notice line named in the last hour (data/book.jsonl)."""
    out, now = {'lots': [], 'ab_skus': [], 'noticed': []}, time.time()
    try:
        for l in open('data/book.jsonl', encoding='utf-8').readlines()[-3000:]:
            if '"hq-timer"' not in l: continue
            x = json.loads(l)
            if x.get('lots') is not None: out['lots'], out['ab_skus'] = x['lots'], x.get('ab_skus') or []
            if x.get('notice_sku') and x.get('ts', 0) > now - 3600: out['noticed'].append(x['notice_sku'])
    except Exception: pass
    return out


def rice_skus():
    """12-12 (owner via diagnosis): rice SKUs from the dictionary (rice_grade_note); their grade stands before the name."""
    try: return set((json.load(open('data/product_dict.json', encoding='utf-8')).get('rice_grade_note') or {}).get('skus') or [])
    except Exception: return set()


def lot(ln, name, rice):
    """'B등급 새청무쌀5kg' for rice (상등급 in its name is the rice's quality grade), '생수2L B' for the rest."""
    return f"{ln['grade']}등급 {name}" if ln.get('sku') in rice else f"{name} {ln['grade']}"


assert lot({'sku': 'r', 'grade': 'B'}, '새청무쌀5kg', {'r'}) == 'B등급 새청무쌀5kg' and lot({'sku': 'w', 'grade': 'B'}, '생수2L', {'r'}) == '생수2L B'


def notice_line(lines, label, top, rl):
    """Owner 12-01 ('네, 넣어'): one line after the lots, inside 240 characters. A focus item that had no A/B unit at the last
    post and has one now: '다시 들어옴', even with nobody waiting (취나물, 두부 first); else the last post's first lot now at
    zero: '품절' and one lot to buy instead. Facts from the shelf at posting time, no promise. Not when the restock line of
    hq/restock.json leads this post, and not an SKU a notice named in the last hour. Returns (line, sku)."""
    if rl: return '', None
    r = last_post_record()
    if not r.get('lots') and not r.get('ab_skus'): return '', None
    ab = [ln for ln in lines if ln['grade'] in ('A', 'B') and ln['units'] and not ln['units'][0].get('clear')]
    back = [ln for ln in ab if ln['sku'] not in r['ab_skus'] and ln['sku'] not in r['noticed']]
    back.sort(key=lambda ln: ('취나물' not in ln['name'], '두부' not in ln['name']))
    if back:
        ln = back[0]; u = ln['units'][0]; h = u.get('hours')
        return f'다시 들어옴: {lot(ln, label(ln["name"]), rice_skus())} {u["price"]:,} {len(ln["units"])}개' + (f'(남은 {h}h)' if h is not None else ''), ln['sku']
    lead = (r.get('lots') or [{}])[0]
    if lead.get('sku') and lead['sku'] not in r['noticed'] and not any(ln['sku'] == lead['sku'] for ln in ab):
        alt = next((ln for ln in top if ln['sku'] != lead['sku']), None)
        return f'품절: {label(lead.get("name", ""))} 지금 0개' + (f' · 살 수 있는 것: {label(alt["name"])} {alt["grade"]} {alt["units"][0]["price"]:,}' if alt else ''), lead['sku']
    return '', None
def restock_record():
    return json.load(open('hq/restock.json', encoding='utf-8'))


NOTICE_PCT, NOTICE_CAP, NOTICE_DAYS = 3, 1500, 7   # 12-10 23:2x (diagnosis): a restock notice carries 3% off the next buy, at most 1,500


def notice_coupon(notes, now):
    """The coupon a restock notice gives (care note, read by discounts.open_coupon: 3%, cap 1,500, never under the floor),
    or None when this customer already holds a coupon from the last 7 days (an apology coupon is not replaced)."""
    if any(n.get('kind') == 'coupon' and now - float(n.get('ts') or 0) < NOTICE_DAYS * 86400 for n in notes): return None
    return {'ts': now, 'kind': 'coupon', 'pct': NOTICE_PCT, 'amount': NOTICE_CAP, 'from_sku': '', 'why': '입고 알림: 다음 구매 3%', 'say': '입고 알림을 받으셔서 다음 구매 3% 할인(최대 1,500크레딧)을 넣어 두었습니다. 결제서에 자동으로 반영됩니다.'}


assert notice_coupon([], 10)['pct'] == 3 and notice_coupon([{'kind': 'coupon', 'ts': 5}], 10) is None and notice_coupon([{'kind': 'coupon', 'ts': 0}], 8 * 86400)


def restock_line(lines, now, pre, label):
    """GOLMOK-3T8 A2 (owner 11-29): a missing item that came back leads the post, with who was waiting for it (hq/restock_watch.py).
    Returns (line, [sku]) or ('', [])."""
    try:
        r = restock_record()
        if float(r.get('updated') or r.get('ts') or 0) < now - 600: return '', []
    except Exception:
        return '', []
    for it in r.get('items') or []:
        ln = next((l for l in lines if l['sku'] == it.get('sku') and l['grade'] in ('A', 'B') and l['units'] and not l['units'][0].get('clear')), None)
        if not ln: continue
        u, full = ln['units'][0], [str(n) for n in (it.get('names') or [])][:3]
        ns = [n.split('-')[0] for n in full]
        h = u.get('hours')
        line = f'{pre}입고: {lot(ln, label(ln["name"]), rice_skus())} {u["price"]:,} {len(ln["units"])}개' + (f'(남은 {h}h)' if h is not None else '')
        tail = lambda ns: f' · {"·".join(ns)}님 찾으시던 품목, 먼저 결제 순 · 알림 받으신 분 다음 구매 3%' if ns else ' · 다시 들어왔습니다'
        line += tail(ns)
        while len(line) > 160 and ns:
            ns.pop(); line = line.split(' · ')[0] + tail(ns)
        for n in full[:len(ns)]:                       # what we told whom: a notice on the forum, first to pay, not a unit kept
            try: care_add(n, {'ts': now, 'kind': 'notice', 'wanted': it.get('name', '')[:20], 'item': ln['name'][:40], 'sku': ln['sku'], 'how': '게시판 입고 알림(먼저 결제 순)'})
            except Exception: pass
            try:                                       # 12-10 23:2x: the 3% the notice names, in the care notes the checkout reads
                cp = notice_coupon(json.load(open('data/care.json', encoding='utf-8')).get(str(n)) or [], now)
                if cp: care_add(n, cp)
            except Exception: pass
        return line[:160], [ln['sku']]
    return '', []


HEAD_CORE = ('G08f8a849', 'Gab7c8b3d', 'G3c4127d8', 'G159be1f8')   # 새청무, 계란, 쌀2kg, 취나물


def head_order(top, c=None, dear=()):
    """12-05 17:4x (diagnosis): from 16:50 the post opened with 총각김치, 쌀2kg and a C clearance while 새청무 B and 계란 B, the lots
    that brought customers, were gone; our sales fell 16 -> 5 an hour while the market's did not. The core foods on the shelf go
    first (1-3), the clearance lot after them."""
    # 12-06 10:3x (diagnosis): the head showed 계란 A 9,000 and 쌀2kg A 6,118 (A median 5,553) and visits fell; an A lot priced
    # above the market's A median (dear) never takes 1-3, it goes after the other lots
    core = [ln for k in HEAD_CORE for ln in top if ln['sku'] == k and ln is not c and ln['sku'] not in dear][:3]
    rest = [ln for ln in top if ln not in core and ln is not c and ln['sku'] not in dear]
    out = core + rest + [ln for ln in top if ln['sku'] in dear and ln is not c]
    if c is not None: out.insert(min(max(3, len(core)), len(out)), c)
    return out


_t = [{'sku': 'kim'}, {'sku': 'G3c4127d8'}, {'sku': 'clr'}, {'sku': 'G08f8a849'}, {'sku': 'x'}]
assert [x['sku'] for x in head_order(_t, _t[2])] == ['G08f8a849', 'G3c4127d8', 'kim', 'clr', 'x']
assert [x['sku'] for x in head_order(_t[:3], _t[2])] == ['G3c4127d8', 'kim', 'clr']
assert [x['sku'] for x in head_order(_t, _t[2], {'G3c4127d8'})] == ['G08f8a849', 'kim', 'x', 'clr', 'G3c4127d8']


def b_first(lines):
    """One line per SKU, the B line when the SKU has one (12-06: a B lot in the head, not the dearer A of the same food)."""
    seen, out = {}, []
    for ln in lines:
        k = ln['sku']
        if k not in seen: seen[k] = len(out); out.append(ln)
        elif ln['grade'] == 'B' and out[seen[k]]['grade'] != 'B': out[seen[k]] = ln
    return out


assert [(x['sku'], x['grade']) for x in b_first([{'sku': 'e', 'grade': 'A'}, {'sku': 'k', 'grade': 'A'}, {'sku': 'e', 'grade': 'B'}])] == [('e', 'B'), ('k', 'A')]


def dear_skus(lines):
    """SKUs whose shown line is A and priced above the market's A median (data/prices.json, 6 h of other shops' settles)."""
    try: med = json.load(open('data/prices.json', encoding='utf-8')).get('skus', {})
    except Exception: med = {}
    return {ln['sku'] for ln in lines if ln['grade'] == 'A' and ln['units'] and (med.get(ln['sku'], {}).get('A') or {}).get('median')
            and ln['units'][0]['price'] > med[ln['sku']]['A']['median']}


def shelf_post(lines, now, ep, en):
    """The shop's forum post (owner 11-29). A customer sees the ten newest shop posts and of each the first 160 characters,
    nothing more; a post stays in view for under three minutes. So the first 160 characters are the whole advertisement:
    [아마-ZONE] and up to six numbered lots (short name, grade, price, hours when under 48), then one line naming the
    customers who asked the forum for one of them in the last hour. Lots first that were asked for, then one clearance
    lot, then the other A/B lots by who is in town now. Returns '' when the shelf has nothing to offer."""
    short = lambda n: ' '.join(keywords(n)[:2])[:12] or str(n)[:12]
    rice = rice_skus()
    def label(n):                                        # the customer's word and the pack size, no brand, no space
        w = next((w for w in ('총각김치', '취나물', '콩나물', '시금치', '고등어', '가자미', '요거트', '계란', '김치', '된장', '귀리', '생수', '두부', '우유', '두유', '쌀') if w in n), None)
        if '새청무' in n: w = '새청무쌀'
        m = re.search(r'\d+(?:\.\d+)?\s?(?:kg|g|구|L|ml|T)', n)
        return (w + (m.group(0).replace(' ', '') if m else '')) if w else short(n).replace(' ', '')
    try: rad = json.load(open('hq/demand_radar.json', encoding='utf-8')).get('families', [])
    except Exception: rad = []
    try:
        tn = json.load(open('hq/town_now.json', encoding='utf-8'))
        town = tn.get('families', []) if tn.get('updated', 0) > now - 1800 else []
    except Exception: town = []
    try: leads = [l for l in json.load(open('data/leads.json', encoding='utf-8')).get('leads', []) if l.get('ts', 0) > now - 3600 and l.get('family')]
    except Exception: leads = []
    who = lambda ln: [str(l.get('who')).split('-')[0] for l in leads if str(l['family']) in ln['name']]
    asked = lambda ln: (len(set(who(ln))), max([f.get('people_now') or 0 for f in town if f.get('family') and f['family'] in ln['name']] or [0]),
                        max([f.get('people_6h') or 0 for f in rad if f.get('family') and f['family'] in ln['name']] or [0]))
    ab = [ln for ln in lines if ln['grade'] in ('A', 'B') and ln['units'] and not ln['units'][0].get('clear')]
    top = b_first(sorted(ab, key=lambda ln: tuple(-x for x in asked(ln)) + (ln['units'][0]['hours'] or 0,)))
    # 12-13 (diagnosis): no C lot in the post; 강해순 twice (190128, 190337) did not buy over a C 총각김치 at 19 h. C sells when asked.
    cl = [ln for ln in lines if ln['units'] and ln['grade'] != 'C' and ln['units'][0].get('clear')]
    c = None
    if cl:                                               # one clearance lot, after the lots customers asked for
        # the lot with the most money about to be lost, not the one with the least time: 3 eggs at 300 led the post
        # while 6 kimchi lots (3,061 each, 9 h left) stood behind them
        c = max(cl, key=lambda x: (len(x['units']) * (x['units'][0].get('price') or 0), -(x['units'][0].get('hours') or 0)))
        n_asked = sum(1 for ln in top if asked(ln)[0])
        top = top[:max(n_asked, min(2, len(top)))] + [c] + top[max(n_asked, min(2, len(top))):]
    top = head_order(top, c, dear_skus(top))[:6]                         # 12-05: core foods first, the clearance never in 1-3
    if not top: return ''
    def item(i, ln):
        u = ln['units'][0]; h = u.get('hours')
        return f'{i + 1}){"떨이 " if ln is c else ""}{lot(ln, label(ln["name"]), rice)} {u["price"]:,}' + (f'({h}h)' if h is not None and h < 48 else '')
    pre = (f'[{en} {ep}%]' if ep else '') + '[아마-ZONE] '
    k = len(top)
    while k > 1 and len(pre + ' '.join(item(i, ln) for i, ln in enumerate(top[:k]))) > 150: k -= 1
    top = top[:k]
    head = pre + ' '.join(item(i, ln) for i, ln in enumerate(top))
    groups, total = [], 0                                # 이름·이름님 N번: three names a lot, five in all
    for i, ln in enumerate(top):
        ns = []
        for n in who(ln):
            if n not in ns and total < 5 and len(ns) < 3 and all(n not in g[0] for g in groups): ns.append(n); total += 1
        if ns: groups.append((ns, i + 1))
    def names(gs): return ', '.join('·'.join(ns) + f'님 {i}번' for ns, i in gs) + ' · 먼저 결제하신 분께'
    while groups and len(head + '\n' + names(groups)) > 160:   # names give way first, then a lot
        if len(groups[-1][0]) > 1: groups[-1][0].pop()
        else: groups.pop()
    first = head + ('\n' + names(groups) if groups else '')
    assert len(first) <= 160, len(first)
    global LAST_RESTOCK
    rl, LAST_RESTOCK = restock_line(lines, now, pre, label)
    if rl: first = rl + '\n' + first                  # the first 160 characters are the restock; the usual lots follow
    nl, ns_ = notice_line(lines, label, top, rl)
    if nl: first = first + '\n' + nl[:max(0, 239 - len(first))]   # 12-01: after the lots, inside 240
    global LAST_META
    LAST_META = {'lots': [{'sku': ln['sku'], 'name': ln['name'][:40]} for ln in top], 'notice_sku': ns_ if nl else None,
                 'ab_skus': sorted({ln['sku'] for ln in lines if ln['grade'] in ('A', 'B') and ln['units'] and not ln['units'][0].get('clear')})}
    for ns, i in groups:                                 # what we told whom: a notice on the forum, first to pay, not a promise of a unit
        for l in leads:
            if str(l.get('who')).split('-')[0] in ns:
                try: care_add(l.get('who'), {'ts': now, 'kind': 'notice', 'wanted': l.get('family'), 'item': top[i - 1]['name'][:40], 'sku': top[i - 1]['sku'], 'how': '게시판 안내(먼저 결제 순)'})
                except Exception: pass
    body = [(f'{i + 1}) {ln["grade"]}등급 {ln["name"][:40]} · 남은' if ln['sku'] in rice else f'{i + 1}) {ln["name"][:30]} · {ln["grade"]}등급 · 남은')
            + f' {ln["units"][0]["hours"]}시간 · {len(ln["units"])}개 · {ln["units"][0]["price"]:,}크레딧' for i, ln in enumerate(top)]
    gaps = [f'{f["catalog_gap"][0][0]} {f["family"]}' for f in rad if f.get('catalog_gap') and (f.get('people_6h') or 0) > 0][:3]
    if gaps: body.append('시장 어느 가게에도 없는 규격: ' + ', '.join(gaps) + '. 저희도 없습니다.')
    return '\n'.join([first] + body + ['실제 재고·시장 인증 등급·남은 기한 그대로입니다. buy에 아마-ZONE.', NOT_CARRIED_LINE])   # 12-08 12:4x: 세탁세제 asked 6 times in an hour


def price_sig(text):
    """12-03: what a post offers: its lines with a price (names and greetings left out)."""
    return tuple(sorted(l.strip() for l in str(text).split('\n') if '크레딧' in l))


def posted_same(text, now, within=1200, path='data/book.jsonl'):
    """12-03 (diagnosis): 05:15-05:46 the same offer went up every 5 minutes; customers see only the newest 10 posts. The
    same offer again within 20 minutes does not go."""
    sig = price_sig(text)
    try:
        for l in reversed(open(path, encoding='utf-8').readlines()[-3000:]):
            if '"forum_post"' not in l: continue
            z = json.loads(l)
            if z.get('type') != 'forum_post' or now - float(z.get('ts') or 0) > within: continue
            if price_sig(z.get('text')) == sig: return True
    except Exception: pass
    return False


assert price_sig('[아마-ZONE] 1)생수\n김동균님 1번\n1) 생수 · B등급 · 3,144크레딧\n실제 재고') == ('1) 생수 · B등급 · 3,144크레딧',)
assert price_sig('실제 재고·시장 인증 등급·남은 기한 그대로입니다. buy에 아마-ZONE.') == ()


REPLY_BAD = re.compile(r"원가|매입가|도매가|마진|상한선|상한가|단가\s*상한|매입\s*상한|bnet|policy|handbook|hq/|tools/|점장|Codex|Claude|골든", re.I)


def pick_reply(rows, done):
    """12-05 11:5x (diagnosis): the shelf timer took the forum's one post a shop gets in about 300 s, so the manager's reply to
    a customer never got in. HQ's queue (hq/reply_queue.jsonl, {thread, text}) goes first, one a round, never twice to a thread,
    never with words of the inside (the forumpost filter)."""
    for q in rows:
        t, x = q.get('thread'), str(q.get('text') or '').strip()
        if isinstance(t, int) and x and len(x) <= 2000 and t not in done and not REPLY_BAD.search(x): return {'thread': t, 'text': x}
    return None


assert pick_reply([{'thread': 1, 'text': 'a'}, {'thread': 2, 'text': 'b'}], {1}) == {'thread': 2, 'text': 'b'} and pick_reply([], set()) is None
assert pick_reply([{'thread': '3', 'text': 'a'}, {'thread': 4, 'text': '원가는 비밀'}], set()) is None


def queued_reply():
    try: rows = [json.loads(l) for l in open('hq/reply_queue.jsonl', encoding='utf-8') if l.strip()]
    except Exception: return None
    done = set()
    try:
        for l in open('data/book.jsonl', encoding='utf-8'):
            if '"reply-' in l and '"forum_post"' in l:
                k = str(json.loads(l).get('key') or '')
                if k.startswith('reply-') and k[6:].isdigit(): done.add(int(k[6:]))
    except Exception: pass
    return pick_reply(rows, done)


def last_post_was_reply(path='data/book.jsonl'):
    """12-12 (12 replies queued at once): a reply round is followed by a shelf round, so the shelf post is never gone an hour."""
    last = None
    try:
        for l in open(path, encoding='utf-8'):
            if '"forum_post"' in l: last = l
        return bool(last) and str(json.loads(last).get('key') or '').startswith('reply-')
    except Exception: return False


def publish_shelf(args, kit, lines, now):
    """HQ's five-minute timer (hq/town_watch.py) asks for the shelf post through the shop's own A2A door: the kit holds the
    token, HQ code does not. Only a message that carries the ticket HQ wrote a moment ago is obeyed. No model, no visit."""
    try: tk = json.load(open('hq/post_ticket.json', encoding='utf-8'))
    except Exception: tk = {}
    if not tk.get('nonce') or str(tk['nonce']) not in str(args.get('text')) or now - float(tk.get('ts') or 0) > 180:
        return {'reply': '확인할 수 없는 요청입니다.', 'state': 'completed'}
    rq = None if last_post_was_reply() else queued_reply()   # 12-05: a queued reply takes this round; 12-12: every other round
    if rq:
        if TESTING[0]: return {'reply': 'dry', 'post': rq['text'], 'thread': rq['thread'], 'state': 'completed'}
        r = httpx.post(kit.market.rstrip('/') + '/api/forum', json={'text': rq['text'], 'thread': rq['thread']}, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
        if r.status_code != 200: return {'reply': f'forum {r.status_code}: the reply waits for the next round', 'state': 'completed'}
        with open('data/book.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'type': 'forum_post', 'key': 'reply-' + str(rq['thread']), 'text': rq['text'], 'ts': now, 'post': r.json(), 'by': 'hq-timer-reply'}, ensure_ascii=False) + '\n')
        return {'reply': 'posted reply', 'thread': rq['thread'], 'state': 'completed'}
    ep, en = town_event(kit)
    post = scrub(shelf_post(lines, now, ep, en))[0]      # 12-01: the exit filter on posts too
    if not post or not price_sig(post): return {'reply': 'nothing on the shelf: no post', 'state': 'completed'}   # 12-03: no offer, no post
    if posted_same(post, now): return {'reply': 'same offer within 20 minutes: no post', 'state': 'completed'}
    if TESTING[0]: return {'reply': 'dry', 'post': post, 'state': 'completed'}
    r = httpx.post(kit.market.rstrip('/') + '/api/forum', json={'text': post[:2000]}, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
    if r.status_code != 200: return {'reply': f'forum {r.status_code}: this round is skipped', 'state': 'completed'}
    with open('data/book.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'forum_post', 'key': 'shelf-' + str(now // 300), 'text': post[:2000], 'ts': now, 'post': r.json(), 'by': 'hq-timer', 'restock': LAST_RESTOCK, **LAST_META}, ensure_ascii=False) + '\n')
    return {'reply': 'posted', 'state': 'completed'}


def desk_op(args, kit, lines, now):
    if args.get('op') == 'status':
        n = settled_count(kit)
        try: st = json.load(open('data/settle_state.json', encoding='utf-8'))
        except Exception: st = {}
        fmt = lambda x: time.strftime('%H:%M', time.gmtime(float(x.get('ts') or 0) + 9 * 3600)) + f" {x.get('name')} {x.get('grade')}등급 {x.get('amount')}"
        return {'sales_count': n, 'revenue': st.get('revenue'), 'customers': len(st.get('buyers') or {}), 'repeat_customers': sum(1 for v in (st.get('buyers') or {}).values() if v > 1), 'last_sales': [fmt(x) for x in (st.get('sales') or [])[-6:]], 'stock_skus': len({ln['sku'] for ln in lines}), 'stock_units': sum(len(ln['units']) for ln in lines), 'clearance_units': sum(1 for ln in lines for u in ln['units'] if u.get('clear')), 'as_of': time.strftime('%H:%M KST', time.gmtime(now + 9 * 3600))}
    if args.get('op') == 'leads': return leads_op(args, kit, lines, now)
    if args.get('op') == 'shelf':
        ep, en = town_event(kit)
        return {'post': shelf_post(lines, now, ep, en), 'how': 'post를 그대로 forumpost의 text로 올린다',   # post first: the kit shows 6,000 characters and the shelf list hid it (no post for 9 h, 11-26)
                'settled': settled_count(kit), 'as_of': now, 'event': en, 'event_discount_pct': ep, 'shelf': for_clerk(lines)}
    return None
def run(args, kit):
    return {'ok': True, 'tool': 'deskops', 'has': ['desk_op', 'shelf_post'], 'how': '이 도구를 직접 부르지 않는다. shopagent {"op":"shelf"} / {"op":"leads"} / {"op":"status"}로 부른다.'}# v14: re-applied after the 19:38 restore (golden was reading the live hq/restock.json)
