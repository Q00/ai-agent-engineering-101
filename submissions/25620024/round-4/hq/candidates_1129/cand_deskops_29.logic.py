import json, re, time, os, io, math, datetime, fcntl, httpx
_M_deskops = True
globals().setdefault('TESTING', [False])
def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())
_need('words', 'shelf', 'townday', 'sales', 'leads')
FOCUS = ('쌀', '계란', '김치', '나물')   # owner 11-27: the four that made money lead every post
def shelf_post(lines, now, ep, en):
    """The shop's forum post. Customers read the first 160 characters of a shop post (11-29): they hold the shop, what
    is on the shelf now (grade, price, time left) and how to buy; nothing else. Order: what the forum asked for most in
    six hours (hq/demand_radar.json), then the four staples. Below: the numbered shelf, what nobody on the market has,
    and the customers who asked for something we hold (11-29: 89 one-customer posts in 48 h brought 4 of them to us)."""
    short = lambda n: ' '.join(keywords(n)[:2])[:12] or str(n)[:12]
    left = lambda h: f'{h // 24}일' if (h or 0) >= 48 else f'{h}시간'
    ab = [ln for ln in lines if ln['grade'] in ('A', 'B') and ln['units'] and not ln['units'][0].get('clear')]
    try: rad = json.load(open('hq/demand_radar.json', encoding='utf-8')).get('families', [])
    except Exception: rad = []
    try:                                                 # the customers in town right now (hq/town_now.json, every 5 minutes) come before the forum's six hours
        tn = json.load(open('hq/town_now.json', encoding='utf-8'))
        town = tn.get('families', []) if tn.get('updated', 0) > now - 1800 else []
    except Exception: town = []
    asked = lambda ln: (max([f.get('people_now') or 0 for f in town if f.get('family') and f['family'] in ln['name']] or [0]),
                        max([f.get('people_6h') or 0 for f in rad if f.get('family') and f['family'] in ln['name']] or [0]))
    def label(n):                                        # the customer's word and the pack size first; the brand is in the numbered list
        w = next((w for w in ('총각김치', '취나물', '콩나물', '시금치', '고등어', '가자미', '요거트', '계란', '김치', '된장', '귀리', '생수', '두부', '우유', '두유', '쌀') if w in n), None)
        m = re.search(r'\d+(?:\.\d+)?\s?(?:kg|g|구|L|ml|T)(?:\s?[x×X]?\s?\d+\s?(?:개|병|팩|봉))?', n)
        if '새청무' in n: w = '새청무쌀'                  # two kinds of 5 kg rice stood in one line as '쌀 5kg' twice
        return (w + (' ' + m.group(0) if m else '')) if w else short(n)
    seen, top = set(), []
    for ln in sorted(ab, key=lambda ln: (-asked(ln)[0], -asked(ln)[1], ln['units'][0]['hours'] or 0)):
        if ln['sku'] not in seen: seen.add(ln['sku']); top.append(ln)
    top = top[:8]
    pre, tail = (f'[{en} {ep}%] ' if ep else '') + '아마-ZONE 재고: ', ' · buy에 아마-ZONE'
    items = [f'{label(ln["name"])} {ln["grade"]} {ln["units"][0]["price"]:,}({left(ln["units"][0]["hours"])})' for ln in top]
    # one clearance line inside the 160 characters (diagnosis 29): the lot with the least time left that is priced to go
    cl = [ln for ln in lines if ln['units'] and (ln['units'][0].get('clear') or (ln['grade'] == 'C' and (ln['units'][0].get('hours') or 99) < 24))]
    last = ''
    if cl:
        ln = min(cl, key=lambda x: (x['units'][0].get('hours') or 0, -len(x['units']))); u = ln['units'][0]
        last = f' / 떨이 {label(ln["name"])} {ln["grade"]} {u["price"]:,}({u["hours"]}시간)'
    k = len(items)
    while k > 1 and len(pre + ' / '.join(items[:k]) + last + tail) > 160: k -= 1
    head = pre + ' / '.join(items[:k]) + last + tail
    body = [f'{i + 1}) {ln["name"][:30]} · {ln["grade"]}등급 · 남은 {left(ln["units"][0]["hours"])} · {len(ln["units"])}개 · {ln["units"][0]["price"]:,}크레딧' for i, ln in enumerate(top)]
    candidates = [ln for ln in lines if ln['grade'] == 'C' and ln['units'] and (ln['units'][0].get('hours') or 0) >= 48]
    if candidates:
        ln = max(candidates, key=lambda x: len(x['units']))
        body.append(f'등급은 C지만 기한이 긴 것: {ln["name"][:30]} · 남은 {left(ln["units"][0]["hours"])} · {len(ln["units"])}개 · {ln["units"][0]["price"]:,}크레딧')
    clear = [ln for ln in lines if ln['units'] and ln['units'][0].get('clear')][:3]
    if clear: body.append('기한 임박 떨이(오늘 드실 분): ' + ' / '.join(f'{short(ln["name"])} {ln["units"][0]["price"]:,}(남은 {ln["units"][0]["hours"]}시간)' for ln in clear))
    gaps = [f'{f["catalog_gap"][0][0]} {f["family"]}' for f in rad if f.get('catalog_gap') and (f.get('people_6h') or 0) > 0][:3]
    if gaps: body.append('찾으시는 분이 많지만 시장 어느 가게에도 없는 규격: ' + ', '.join(gaps) + '. 저희도 없습니다.')
    try:                                                 # customers who wrote in the last 45 minutes that they could not find what we hold
        leads = [l for l in json.load(open('data/leads.json', encoding='utf-8')).get('leads', []) if l.get('ts', 0) > now - 45 * 60]
    except Exception: leads = []
    for i, ln in enumerate(top):
        who = []
        for l in leads:
            nm = str(l.get('who')).split('-')[0]
            if l.get('family') and str(l['family']) in ln['name'] and nm not in who: who.append(nm)
        fam = next((str(l['family']) for l in leads if l.get('family') and str(l['family']) in ln['name']), '')
        if who: body.append(', '.join(n + '님' for n in who[:len(ln['units']) + 2]) + f': 찾으시던 {fam}, {i + 1}번에 있습니다 (재고 {len(ln["units"])}개, 문의 순).')
    if sum(any(w in ln['name'] for ln in top) for w in FOCUS) >= 2: body.append('집밥 기본(쌀·계란·김치·나물)은 도매 창마다 채웁니다.')
    return '\n'.join([head] + body + ['실제 재고·시장 인증 등급·남은 기한 그대로입니다. 말씀해 주시면 결제서를 바로 드립니다.'])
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
    return {'ok': True, 'tool': 'deskops', 'has': ['desk_op', 'shelf_post'], 'how': '이 도구를 직접 부르지 않는다. shopagent {"op":"shelf"} / {"op":"leads"} / {"op":"status"}로 부른다.'}