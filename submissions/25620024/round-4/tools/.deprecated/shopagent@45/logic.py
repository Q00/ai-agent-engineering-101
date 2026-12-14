"""shopagent (응대 틀): the shop's A2A handler. An answer is three steps over one dict: understand (rules pick a plain
question, else a manager model reads it, else the shelf is searched), quote (prices, reservation, one signed checkout),
compose (the reply in its fixed form). The work is in six tools this one loads, each under 12,000 characters so the
branch manager can read and re-forge it: pricing, matching, managers, members, checkout, shopdesk.
History: v1-v18 forged by the agent; v19-v43 one file written by HQ in a contingency (44,000 characters, unreadable
to the agent); v44 split by HQ on 11-25 so that later changes are the agent's.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx

_M_shopagent = True
globals().setdefault('TESTING', [False])               # set by shopagent.run(): a test must not leave records that look like customers


def _need(*mods):
    """Other tools this one builds on, read from tools/<name>/logic.py into this namespace (once)."""
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('pricing', 'matching', 'managers', 'members', 'checkout', 'shopdesk')
def visit(rec):
    if TESTING[0]: return
    try:
        with open('data/visits.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass


def understand(c):
    """Step 1 of an answer: what does the customer want? Rules pick a plain question; otherwise a manager model reads the
    message; if no manager answers, the shelf is searched by code. Returns {'defer': True} for a complaint, else None,
    and fills c: d, who, step, picks, missing, vip, discounts (pct, rpct, epct), care lines."""
    t, now, args, kit, lines, log, dry, haggled, next_open = c['t'], c['now'], c['args'], c['kit'], c['lines'], c['log'], c['dry'], c['haggled'], c['next_open']
    settled = settled_count(kit)
    nth = None if settled is None else settled + 1
    promo = nth in (1, 10, 20, 30)
    by_id = {ln['id']: ln for ln in lines}
    # step 1: rules
    ruled = rule_pick(t, lines, args.get('history'))
    d, who, step = None, None, 'rule'
    if ruled:
        d = {'intent': 'buy', 'pick': [ln['id'] for ln in ruled], 'qty': {}, 'missing': [], 'haggle_pct': 0, 'advice': ''}
    else:                                                # step 2: a manager model
        step = 'model'
        note = (f'[행사] 지금 결제하시는 분이 우리 가게 {nth}번째 구매라 첫 상품이 10% 할인된다. 할인은 코드가 넣는다.') if promo else ''
        memo = customer_memo(args.get('claimed_from'))
        try:
            cn, _ = care_for(args.get('claimed_from'), now)
            if cn and not args.get('history'): memo += ' [CS 메모] 이 손님에게 먼저 챙길 일: ' + '; '.join(f'{n.get("kind")} {n.get("wanted") or ""} {n.get("item") or ""} {n.get("spec_gap") or ""}'.strip() for n in cn[:3]) + ' (사과·안내 문장은 가게 코드가 첫 줄에 붙인다. advice에서 같은 말을 되풀이하지 말고 그 일과 이어지는 도움만 준다.)'
        except Exception: pass
        d, who = ask_clerk(t, args.get('history'), for_clerk(lines), (note + '\n' + memo).strip())
        if d is None:                                    # both managers busy or down: the shelf answers, by code
            step = 'fallback'
            hits = match_lines(t, lines)
            best = sorted(hits.values(), key=lambda v: -max(n for n, _ in v))[:1]
            pick = [sorted([l for _, l in v], key=lambda l: (l['grade'] not in ('A', 'B'), l['grade']))[0]['id'] for v in best]
            d = {'intent': 'buy', 'pick': pick, 'qty': {}, 'missing': [], 'haggle_pct': 0,
                 'advice': '지금 점장이 다른 손님을 응대하고 있어 재고에서 바로 찾아 드렸습니다. 더 물어보실 것은 다시 말씀해 주세요.'}
    if d.get('intent') == 'complaint':
        visit({**log, 'step': step, 'result': 'defer', 'clerk': who})
        return {'defer': True}
    qty = d.get('qty') if isinstance(d.get('qty'), dict) else {}
    vip = None if dry else vip_of(args.get('claimed_from'))
    picks = []
    for pid in (d.get('pick') or [])[:3]:
        ln = by_id.get(str(pid))
        if not ln: continue
        try: n = max(1, min(int(qty.get(pid, 1)), len(ln['units']), 3))
        except Exception: n = 1
        us = sorted(ln['units'], key=lambda u: -(u['hours'] or 0)) if vip else ln['units']   # a VIP gets the freshest unit
        picks += [(ln, u) for u in us[:n]]
    missing = []
    for m in [str(m)[:30] for m in (d.get('missing') or []) if str(m).strip()][:4]:
        found = match_lines(m, lines)                    # the manager said we do not have it; the shelf says we do
        if found:
            v = sorted(found.values(), key=lambda v: -max(n for n, _ in v))[0]
            ln = sorted([l for _, l in v], key=lambda l: (l['grade'] not in ('A', 'B'), l['grade']))[0]
            if all(ln['sku'] != p[0]['sku'] for p in picks): picks.append((ln, ln['units'][0]))
        else:
            missing.append(m)
    picks = picks[:4]
    rpct, bought = regular_pct(args.get('claimed_from'))  # a returning customer
    cnotes, cseen = ([], set()) if dry or args.get('history') else care_for(args.get('claimed_from'), now)
    clines = care_lines(args.get('claimed_from'), cnotes, lines, next_open)
    epct, ename = town_event(kit)                         # payday / market day
    pct = 0
    if d.get('intent') == 'haggle' and not haggled:
        try: pct = max(0.0, min(5.0, float(d.get('haggle_pct') or 0)))
        except Exception: pct = 0
    c.update(d=d, who=who, step=step, picks=picks, missing=missing, vip=vip, settled=settled, nth=nth, promo=promo, pct=pct,
             rpct=rpct, bought=bought, epct=epct, ename=ename, cnotes=cnotes, cseen=cseen, clines=clines)
    return None


def compose(c):
    """Step 3 of an answer: the reply in its fixed form. What we owe this customer first, then the quote lines, what we do
    not have, the manager's sentence of advice, and how to pay."""
    t, now, args, lines, dry, next_open = c['t'], c['now'], c['args'], c['lines'], c['dry'], c['next_open']
    d, missing, options, body, any_event, vip = c['d'], c['missing'], c['options'], c['body'], c['any_event'], c['vip']
    nth, rpct, bought, epct, ename, clines, cnotes, cseen = c['nth'], c['rpct'], c['bought'], c['epct'], c['ename'], c['clines'], c['cnotes'], c['cseen']
    if missing:
        when = ''
        try: when = time.strftime(' 다음 도매 창은 %H:%M쯤입니다.', time.gmtime(float(next_open) + 9 * 3600)) if next_open else ''
        except Exception: when = ''
        body.append(f'- {", ".join(missing)}: 지금 재고에 없습니다.{when} 들여올 품목으로 적어 두었습니다.')
        if not dry: care_add(args.get('claimed_from'), {'ts': now, 'kind': 'missing', 'wanted': missing})
        try:
            if TESTING[0]: raise RuntimeError('test')
            with open('data/asks.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'ts': now, 'from': args.get('claimed_from'), 'missing': missing, 'text': t[:200]}, ensure_ascii=False) + '\n')
        except Exception:
            pass
    advice = str(d.get('advice') or '').strip()[:300]
    if not options and not missing:                      # nothing to quote: the manager's own words, or the shelf
        top = [ln for ln in lines if ln['grade'] in ('A', 'B')][:6]
        body = ['지금 드릴 수 있는 것:'] + ['- ' + line_text(ln['name'], ln['grade'], ln['units'][0]['hours'], ln['units'][0]['price']).replace(' · 결제서 드립니다', '') for ln in top] + ['원하시는 것을 말씀해 주시면 바로 결제서를 드립니다.']
    head = f'오픈 기념 특가 찬스: {nth}번째 구매 10% 할인 적용\n' if any(o['promo'] for o in options) else ''
    if rpct and options: head = f'다시 찾아 주셔서 감사합니다. 지난 구매 {bought}번, 단골 할인 {rpct}%를 넣었습니다.\n' + head
    if vip and options and not args.get('history'):
        who_ = str(args.get('claimed_from')).split('-')[0]
        head = (f'{who_}님, 늘 찾아 주셔서 고맙습니다.' + (' 게시판에 남겨 주신 이야기도 잘 읽었습니다.' if vip.get('review') else '')
                + ' 같은 상품 중 남은 기한이 가장 긴 것으로 골라 두었습니다.\n') + head
    if any_event: head = f'오늘은 {ename}입니다. {ename} 특가 {epct}%를 넣었습니다.\n' + head
    if clines:                                           # what we owe this customer comes first, by code, once
        head = '\n'.join(clines) + '\n' + head
        try:
            if not TESTING[0]:
                with open('data/care_seen.json', 'w', encoding='utf-8') as f:
                    f.write(json.dumps(sorted(cseen | {f'{args.get("claimed_from")}:{n.get("kind")}:{n.get("ts")}' for n in cnotes})[-800:]))
        except Exception: pass
    reply = head + '\n'.join(body) + ('\n' + advice if advice else '')
    if len(options) > 1: reply += f'\n결제서는 첫 상품({options[0]["name"][:18]}) 것을 먼저 드립니다. 결제하신 뒤 다음 상품 이름을 말씀해 주시면 그 결제서를 바로 드립니다.'
    if options: reply += f'\n등급 {options[0]["claim"]}은 결제서에 적혀 있고, 시장이 정산할 때 맞는지 확인해 기록합니다. 보증은 구매 후 {options[0]["warranty_hours"]}시간입니다.'   # 20:20: the longer note about the empty certificate field confused a customer
    if options: reply += '\n견적은 5분간 잡아 둡니다. 결제서(checkout_jwt)는 이 답장의 데이터에 그대로 들어 있습니다. 옮겨 적지 말고 buy에 가게 이름 아마-ZONE만 넣으시면 결제됩니다.'
    c['body'] = body
    return reply


def run(args, kit):
    t, now = str(args.get('text', '')), int(time.time())
    TESTING[0] = bool(getattr(kit, '_testing', False))
    write_card()
    os.makedirs('data', exist_ok=True)
    log = {'ts': now, 'from': args.get('claimed_from'), 'task': args.get('task_id'), 'text': t[:400],
           'history_len': len(args.get('history') or [])}
    next_open = None
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')},
                      timeout=8).json()
        inv = r['units']
        next_open = (r.get('restock') or {}).get('opens_at')
    except Exception:
        inv = []
    used, haggled, mine = set(), False, set()
    try:
        for l in open('data/book.jsonl', encoding='utf-8'):
            z = json.loads(l)
            if z.get('type') == 'quote' and args.get('task_id') and z.get('task') == args.get('task_id'): mine.add(str(z.get('unit')))
            if z.get('type') == 'reservation' and z.get('reserved_until', 0) > now: used.add(str(z.get('unit')))
            if z.get('type') == 'haggle' and args.get('task_id') and z.get('task') == args.get('task_id'): haggled = True
    except Exception:
        pass
    used -= mine                                         # what this customer was quoted is still theirs to ask about and buy
    dry = args.get('claimed_from') == '운영자-점검'      # HQ's check: same answer, but nothing is reserved, booked or signed
    lines = shelf(inv, used, now)
    if not getattr(kit, '_testing', False): write_live(lines, now)   # the mini app's numbers
    op = desk_op(args, kit, lines, now)
    if op is not None: return op
    c = {'t': t, 'now': now, 'args': args, 'kit': kit, 'lines': lines, 'log': log, 'dry': dry, 'haggled': haggled, 'next_open': next_open}
    if understand(c): return {'defer': True}
    quote(c)
    reply = compose(c)
    options, missing = c['options'], c['missing']
    # A quote closes the task (11-25 21:10). While a task stays open the kit keeps every earlier artifact on it, and a
    # customer's kit pays the FIRST checkout it finds: two customers who came back for a second item in the same talk paid
    # their first (already sold) checkout again; the transfer went through and the settlement failed (unit_in_stock).
    # A closed task makes the next message a new one, with only its own checkout. A reply without a checkout stays open.
    out = {'reply': reply, 'state': 'completed' if options else 'input_required'}
    if options: out['data'] = options[0]                 # the one checkout; the customer's kit pays it by the shop's name alone
    if dry: log['from'] = '운영자-점검'
    visit({**log, 'step': c['step'], 'clerk': c['who'], 'intent': c['d'].get('intent'), 'result': 'quoted' if options else ('missing' if missing else 'talked'),
           'picks': [(o['name'][:20], o['claim'], o['price']) for o in options], 'missing': missing, 'reply': reply[:600]})
    if not getattr(kit, '_testing', False): write_live(lines, now)   # a test must not overwrite the app's numbers
    return out
