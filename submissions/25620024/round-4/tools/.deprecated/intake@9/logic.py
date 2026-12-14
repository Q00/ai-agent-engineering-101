"""intake (세일즈): step 1 of an answer: what the customer wants. Rules, else a manager model, else the shelf by code.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_intake = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


_need('shelf', 'townday', 'match', 'clerkcall', 'sales', 'carenotes', 'carelines', 'vip', 'live')
def understand(c):
    """Returns {'defer': True} for a complaint, else None, and fills c: d, who, step, picks, missing, vip and the discounts."""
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
        ans = refund_answer(args.get('claimed_from')) if '환불' in t else ''
        if ans:                                          # already paid back: the note answers, at once and the same every time
            visit({**log, 'step': step, 'result': 'refund_answered', 'clerk': who, 'reply': ans})
            return {'reply': ans, 'state': 'completed'}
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
        # a VIP gets the freshest unit, but not when they ask for the clearance lot or name its price: on 11-29 07:11 a regular
        # came for the posted 'clearance eggs C 300' and was quoted the 4,809 lot
        us = sorted(ln['units'], key=lambda u: -(u['hours'] or 0)) if vip and not CHEAP.search(t) else list(ln['units'])
        nums = {int(x.replace(',', '')) for x in re.findall(r'\d[\d,]{2,}', t)}
        us = sorted(us, key=lambda u: u['price'] not in nums)   # the lot whose price the customer wrote comes first
        picks += [(ln, u) for u in us[:n]]
    # 11-29: a manager model sent the soybean-paste checkout six times in 23 hours to a customer who asked for stewing pork
    # (찌개용 한돈 G97c3d80d). After the model, before any checkout: a SKU the customer wrote is the only thing quoted; and when
    # they named a product of the market and nothing the model picked shares a word with what they said, nothing is quoted.
    asked = set(re.findall(r'G[0-9a-f]{8}', t))
    # the dictionary decides first (owner 11-29): a pick it calls another product than the one named gets no checkout, whoever
    # picked it; what it is unsure of passes. Without a dictionary the word rules below stand as before.
    if pdict():
        picks = [(ln, u) for ln, u in picks if pd_fits(t, ln['sku']) != 'no']
    elif asked: picks = [(ln, u) for ln, u in picks if ln['sku'] in asked]
    if pdict(): pass
    elif False: pass
    # 'shares a word' is read off the text itself, not through match_lines: 나물이나, 된장이나, 우유나 carry a particle that
    # match_lines does not strip, and the first version of this guard (09:18) would have refused one honest quote in five.
    elif not pdict() and step != 'rule' and picks and names_product(t):
        # a customer says 나물이나 and the product is 취나물: a word of theirs, cut back from its end to two letters, sits inside a
        # product word. 등급 (in 상등급) and the words every request has do not count.
        skip = {'국내', '재고', '상품', '가격', '등급', '기한', '수량', '실제', '오늘', '확인', '결제', '안녕', '판매', '구매', '가족', '필요', '조건', '정도', '냉장', '냉동',
                '신선', '시장', '인증', '서명', '가게', '지금', '혹시', '알려', '부탁', '있으', '찾고', '싶어', '주시', '주세', '소비', '유통', '남은', '최종'}
        toks = [x for x in re.findall(r'[가-힣]{2,}', t) if x[:2] not in skip]
        def said_it(ln):
            kws = [w for w in keywords(ln['name']) if not w[0].isdigit() and '등급' not in w]
            return any(x[:n] in w for x in toks for n in range(len(x), 1, -1) for w in kws if len(w) >= 2) \
                or any(len(w) == 1 and re.search('(?<![가-힣])' + re.escape(w), t) for w in kws) \
                or any(x in w for x in re.findall(r'(?<![가-힣])([쌀김떡빵차물무파꿀콩잣밤배감])(?![가-힣])', t) for w in kws)   # one-syllable foods: 쌀 in 햅쌀
        if not any(said_it(ln) or match_lines(t, [ln]) for ln, _ in picks): picks = []
    missing = []
    for m in [str(m)[:30] for m in (d.get('missing') or []) if str(m).strip()][:4]:
        found = match_lines(m, lines)                    # the manager said we do not have it; the shelf says we do
        if found:
            v = sorted(found.values(), key=lambda v: -max(n for n, _ in v))[0]
            ln = sorted([l for _, l in v], key=lambda l: (l['grade'] not in ('A', 'B'), l['grade']))[0]
            if all(ln['sku'] != p[0]['sku'] for p in picks): picks.append((ln, ln['units'][0]))
        else:
            missing.append(m)
    # 11-29 14:03: a customer asked for hiking boots, vegetables, toothpaste and fish side dishes and got a kimchi checkout: the
    # dictionary had refused the model's pick, and the step above put a shelf match for one of the 'missing' words back in.
    # What comes back that way passes the same dictionary check.
    if pdict(): picks = [(ln, u) for ln, u in picks if pd_fits(t, ln['sku']) != 'no']
    # 11-27 06:18: 'that mackerel, I will take it, send the checkout' three times, and three times the clearance unit was
    # kept back because the words 'cheap' or 'today' were not in the message. In a follow-up message with intent buy the
    # customer has seen the unit's hours; the quote line says clearance and the hours again. Their own conditions still hold.
    picks, cond = keep_conditions(t + (' 떨이' if args.get('history') and d.get('intent') == 'buy' else ''), picks[:4])
    if cond: d['advice'] = cond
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


def run(args, kit):
    return {'ok': True, 'tool': 'intake', 'has': ['understand']}
