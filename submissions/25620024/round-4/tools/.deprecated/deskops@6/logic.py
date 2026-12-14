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
    short = lambda n: ' '.join(keywords(n)[:2])[:12] or str(n)[:12]
    ab = [ln for ln in lines if ln['grade'] in ('A', 'B') and ln['units'] and not ln['units'][0].get('clear')]
    seen, top = set(), []
    for ln in sorted(ab, key=lambda ln: (not any(w in ln['name'] for w in FOCUS), not any(w in ln['name'] for w in ('시금치', '가자미', '고등어', '두부', '쌈채소')), ln['grade'], -(ln['units'][0]['hours'] or 0))):
        if ln['sku'] not in seen: seen.add(ln['sku']); top.append(ln)
    top = top[:6]
    hm = time.strftime('%H:%M', time.gmtime(now + 9 * 3600))
    head = (f'[{en} 특가 {ep}%] ' if ep else '') + f'아마-ZONE {hm} 재고: ' + ' / '.join(f'{short(ln["name"])} {ln["grade"]}등급 {ln["units"][0]["price"]:,}' for ln in top)
    head = head[:200] + ' · buy에 아마-ZONE'
    candidates = [ln for ln in lines if ln['grade'] == 'C' and ln['units'] and (ln['units'][0].get('hours') or 0) >= 48]
    if candidates:
        ln = max(candidates, key=lambda x: len(x['units']))
        feature = f'{ln["name"]} · 등급은 C지만 남은 기한 {ln["units"][0]["hours"] // 24}일 · {ln["units"][0]["price"]:,}크레딧 · 재고 {len(ln["units"])}개'
        head = feature + ' / ' + head
        head = head[:200] + ' · buy에 아마-ZONE' if len(head) > 216 else head
    body = [f'- {ln["name"]} · {ln["grade"]}등급 · 남은 {ln["units"][0]["hours"]}시간 · {ln["units"][0]["price"]:,}크레딧 · 재고 {len(ln["units"])}개' for ln in top]
    clear = [ln for ln in lines if ln['units'] and ln['units'][0].get('clear')][:3]
    if clear: body.append('기한 임박 떨이(오늘 드실 분): ' + ' / '.join(f'{short(ln["name"])} {ln["units"][0]["price"]:,}(남은 {ln["units"][0]["hours"]}시간)' for ln in clear))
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