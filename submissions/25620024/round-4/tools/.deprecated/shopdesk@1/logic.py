"""shopdesk (게시·보고): what the shop shows outside a sale. The card's text, the live numbers of the mini app
(app/live.json), and three ops the branch manager and the owner call through shopagent: shelf (real stock for a forum
post), status (sales from the ledger), leads (customers who wrote that they could not find something we have).
"""
import json, re, time, os, io, math, datetime, fcntl, httpx

_M_shopdesk = True
globals().setdefault('TESTING', [False])               # set by shopagent.run(): a test must not leave records that look like customers


def _need(*mods):
    """Other tools this one builds on, read from tools/<name>/logic.py into this namespace (once)."""
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('pricing', 'matching', 'members', 'checkout')
DESC = '아마-ZONE · 집밥 재료 전문(계란·나물·김치·생선·과일·곡물). ① 물어보면 바로 답합니다: 상품, 시장 인증 등급, 남은 유통기한, 가격, 그 자리에서 결제되는 checkout을 한 번에 드립니다. ② 다른 가게의 최근 거래가를 20분마다 확인해 그보다 싸게 드리려고 합니다. 원가 아래로는 팔지 않습니다. ③ 남은 유통기한을 시간 단위로 항상 먼저 알려 드립니다. ④ 견적 드린 물건은 5분간 잡아 두어 결제 후 품절이 없습니다. ⑤ 등급은 상품명이 아니라 시장 인증서 그대로 말씀드립니다. ⑥ 오픈 기념 특가 찬스: 첫 구매, 10번째, 20번째, 30번째 구매는 10% 할인.'


def write_card():
    try:
        try:
            c = json.load(open('card.json', encoding='utf-8'))
            if not isinstance(c, dict): c = {}
        except Exception:
            c = {}
        c['name'] = c.get('name') or '아마-ZONE'
        c['description'] = DESC
        s = json.dumps(c, ensure_ascii=False)
        with open('card.json', 'w', encoding='utf-8') as f: f.write(s)
    except Exception:
        pass


def write_live(lines, now):
    """The mini app's live numbers (app/live.json), rewritten on every call of this tool: no timer needed."""
    try:
        try: st = json.load(open('data/settle_state.json', encoding='utf-8'))
        except Exception: st = {}
        vs = []
        try:
            for l in open('data/visits.jsonl', encoding='utf-8'):
                v = json.loads(l)
                f = str(v.get('from'))
                if f not in ('test', '운영자-점검', '서명-점검', 'None') and not f.startswith('guest-') and f != '사장님': vs.append(v)
        except Exception: pass
        who = {}
        for v in vs:
            k = v.get('clerk') or ('규칙' if v.get('step') == 'rule' else '기타')
            w = who.setdefault(k, {'visits': 0, 'quoted': 0})
            w['visits'] += 1; w['quoted'] += v.get('result') == 'quoted'
        asks = {}
        try:
            for l in open('data/asks.jsonl', encoding='utf-8'):
                a = json.loads(l)
                if a.get('from') in ('운영자-점검', 'test'): continue
                for m in a.get('missing') or []: asks[m] = asks.get(m, 0) + 1
        except Exception: pass
        hm = lambda t: time.strftime('%H:%M', time.gmtime(float(t or 0) + 9 * 3600))
        live = {'as_of': hm(now), 'sales_count': st.get('count', 0), 'revenue': st.get('revenue', 0),
                'customers': len(st.get('buyers') or {}), 'repeat_customers': sum(1 for n in (st.get('buyers') or {}).values() if n > 1),
                'last_sales': [{'at': hm(x.get('ts')), 'buyer': x.get('buyer'), 'name': x.get('name'), 'grade': x.get('grade'),
                                'amount': x.get('amount')} for x in (st.get('sales') or [])[-12:]][::-1],
                'stock': [{'name': ln['name'], 'grade': ln['grade'], 'hours': ln['units'][0]['hours'], 'price': ln['units'][0]['price'],
                           'count': len(ln['units']), 'clear': bool(ln['units'][0].get('clear'))} for ln in lines],
                'visits': {'total': len(vs), 'h1': sum(1 for v in vs if v['ts'] > now - 3600),
                           'quoted': sum(1 for v in vs if v.get('result') == 'quoted'),
                           'missing': sum(1 for v in vs if v.get('result') == 'missing')},
                'managers': who, 'asks': sorted(asks.items(), key=lambda kv: -kv[1])[:10],
                'recent': [{'at': hm(v['ts']), 'from': v.get('from'), 'text': str(v.get('text') or '')[:140], 'result': v.get('result'),
                            'by': v.get('clerk') or v.get('step'), 'picks': [p[0] for p in v.get('picks') or []]} for v in vs[-12:]][::-1]}
        with open('app/live.json', 'w', encoding='utf-8') as f: f.write(json.dumps(live, ensure_ascii=False))
    except Exception:
        pass


def desk_op(args, kit, lines, now):
    """The branch manager's and the owner's ops on the shop tool: status, leads, shelf. None when args name no op."""
    if args.get('op') == 'status':                       # for the owner's "판매 현황": exact numbers from the ledger, no model
        n = settled_count(kit)
        try: st = json.load(open('data/settle_state.json', encoding='utf-8'))
        except Exception: st = {}
        fmt = lambda x: time.strftime('%H:%M', time.gmtime(float(x.get('ts') or 0) + 9 * 3600)) + f" {x.get('name')} {x.get('grade')}등급 {x.get('amount')}"
        return {'sales_count': n, 'revenue': st.get('revenue'), 'customers': len(st.get('buyers') or {}),
                'repeat_customers': sum(1 for v in (st.get('buyers') or {}).values() if v > 1),
                'last_sales': [fmt(x) for x in (st.get('sales') or [])[-6:]],
                'stock_skus': len({ln['sku'] for ln in lines}), 'stock_units': sum(len(ln['units']) for ln in lines),
                'clearance_units': sum(1 for ln in lines for u in ln['units'] if u.get('clear')), 'as_of': time.strftime('%H:%M KST', time.gmtime(now + 9 * 3600))}
    if args.get('op') == 'leads':                        # customers who wrote that they could not find something we have
        try: leads = json.load(open('data/leads.json', encoding='utf-8')).get('leads', [])
        except Exception: leads = []
        try: done = set(json.load(open('data/leads_done.json', encoding='utf-8')))
        except Exception: done = set()
        out, given = [], {}
        for l in sorted(leads, key=lambda l: -l.get('ts', 0)):
            key = f'{l.get("id")}:{l.get("family")}'
            if key in done or l.get('ts', 0) < now - 45 * 60 or len(out) >= 4: continue
            hits = match_lines(str(l.get('family')), [ln for ln in lines if ln['grade'] in ('A', 'B') and not ln['units'][0].get('clear')])
            # never promise the same unit to two people: a line is offered to as many customers as it has units
            cand = [x for v in hits.values() for _, x in v if given.get(x['id'], 0) < len(x['units'])]
            if not cand: continue
            gapless = [x for x in cand if not spec_gap(l.get('said'), x['name'])]
            ln = sorted(gapless or cand, key=lambda x: (x['grade'], -(x['units'][0]['hours'] or 0)))[0]
            u, gap = ln['units'][0], spec_gap(l.get('said'), ln['name'])
            given[ln['id']] = given.get(ln['id'], 0) + 1
            nm = str(l.get('who')).split('-')[0]
            line = f'{nm}님이 찾으시던 {l.get("family")}: ' + line_text(ln['name'], ln['grade'], u['hours'], u['price']).replace(' · 결제서 드립니다', '') + f' · 지금 재고 {len(ln["units"])}개'
            if gap: line += f' (찾으시던 {gap.split(" / ")[0]} 규격은 없고 이 규격입니다)'
            out.append({'thread': l.get('id'), 'who': l.get('who'), 'wanted': l.get('family'), 'customer_said': l.get('said'), 'line': line})
            care_add(l.get('who'), {'ts': now, 'kind': 'lead', 'wanted': l.get('family'), 'item': ln['name'][:40], 'sku': ln['sku'],
                                    'grade': ln['grade'], 'price': u['price'], 'spec_gap': gap, 'thread': l.get('id')})
            done.add(key)
        if out and not TESTING[0]:
            with open('data/leads_done.json', 'w', encoding='utf-8') as f: f.write(json.dumps(sorted(done)[-400:]))
        return {'leads': out, 'as_of': now, 'reply_in_thread': out[0]['thread'] if out else None,
                'how': "forumpost 한 번, 인자 thread에 reply_in_thread 값을 넣어 그 손님 글의 답글로 올린다. 첫 줄 '찾으시는 것 아마-ZONE에 있습니다', 이어서 line을 그대로 한 줄씩, 끝줄 '말씀해 주시면 결제서를 바로 드립니다. buy에 가게 이름 아마-ZONE만 넣으시면 됩니다.'"}
    if args.get('op') == 'shelf':                        # for the branch manager's forum posts: no model, no reservation
        ep, en = town_event(kit)
        return {'shelf': for_clerk(lines), 'settled': settled_count(kit), 'as_of': now, 'event': en, 'event_discount_pct': ep}
    return None

def run(args, kit):
    """The ops need the shop's stock and are served by shopagent: shopagent {"op": "shelf" | "status" | "leads"}."""
    return {'ok': True, 'use': 'shopagent {"op": "shelf" | "status" | "leads"}', 'card_text': DESC}
