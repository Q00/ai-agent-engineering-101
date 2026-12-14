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
    LIFE_WISH = re.compile(r'기한.{0,6}(긴|길|넉넉|많이|여유|오래)|오래\s*(두|보관|먹)|넉넉한\s*기한|신선한\s*걸로|최대한\s*신선')
    for pid in (d.get('pick') or [])[:3]:
        ln = by_id.get(str(pid))
        if not ln: continue
        try: n = max(1, min(int(qty.get(pid, 1)), len(ln['units']), 3))
        except Exception: n = 1
        # a VIP gets the freshest unit, but not when they ask for the clearance lot or name its price: on 11-29 07:11 a regular
        # came for the posted 'clearance eggs C 300' and was quoted the 4,809 lot
        # 12-12 05:05 (diagnosis; 양명자 8,478 quoted with an 8,148 one of the same grade free): the cheapest free unit by default
        # (shelf sorts units by price); the freshest only for a customer who asked about shelf life
        us = sorted(ln['units'], key=lambda u: -(u['hours'] or 0)) if LIFE_WISH.search(t) and not CHEAP.search(t) else list(ln['units'])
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
    # 11-30 02:55: '[매일] 바이오 그릭요거트 80g 16입(G40ad2346)' was answered with a checkout for 후디스 yogurt: the dictionary does
    # not hold every SKU of the market, so a code it does not know passed as 'yogurt'. A SKU the customer wrote is the only
    # thing quoted for it; one we do not hold is said missing by its code (an item of the same use may still be offered).
    if asked:
        picks = [(ln, u) for ln, u in picks if ln['sku'] in asked]
        if not picks: d['missing'] = list(dict.fromkeys(list(d.get('missing') or []) + sorted(asked)))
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
    # a price phrase the model put under missing ('7,500원짜리 재고') is neither matched on the shelf nor answered as missing: see below
    pricey = lambda m: re.search(r'\d[\d,]{2,}\s*(?:원|크레딧)|원짜리', m) and not (pdict() and ask(pdict(), m)['families'])
    missing = []
    for m in [str(m)[:30] for m in (d.get('missing') or []) if str(m).strip() and not pricey(str(m))][:4]:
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
    # 11-29 09:20 (diagnosis): '멸균두부나 연두부는 원하지 않습니다' and the silken tofu named '…멸균두부 연두부…' was quoted. What the
    # customer rules out is never quoted; and every product they named gets an answer: 쌀 in '두부, 찌개 채소, 그리고 쌀' was
    # neither quoted nor called missing, and the customer bought rice at another shop.
    # 11-29 21:34 (consult 1795957338-0, DIAG-6K8): '포럼에서 본 7,500원짜리 재고' went to missing and was answered 'the market does
    # not carry it'. A price is a pointer, not a product: (a) with a product word the dictionary finds the product below and the
    # price only compares; (b) a price alone picks the one shelf product at exactly that price; (c) none or several: ask which.
    said = {int(x.replace(',', '')) for x in re.findall(r'(\d[\d,]{2,})\s*(?:원|크레딧)', t)}
    if said:
        if not picks and not (pdict() and ask(pdict(), t)['families']):
            at = {ln['sku']: (ln, u) for ln in lines for u in ln['units'] if u.get('price') in said and not u.get('clear')}
            if len(at) == 1: picks.append(next(iter(at.values())))
            elif not missing:
                d['advice'] = (f'말씀하신 조건({", ".join(f"{x:,}원" for x in sorted(said))})만으로는 어떤 상품인지 하나로 정할 수 없습니다. '
                               '보신 상품의 품목명(예: 계란 20구)을 알려 주시면 지금 재고·등급·기한·가격을 바로 확인해 드립니다.')
    no = ruled_out(t)
    missing = [m for m in missing if not any(x == m or (len(x) >= 2 and x in m) for x in no)]   # 12-14: '설탕이나 꿀이 안 들어갔는지' is not a want
    if no: picks = [(ln, u) for ln, u in picks if not any(w in ln['name'].replace(' ', '') for w in no)]
    if pdict() and len(missing) < 4:
        # a 'missing' the dictionary cannot name ('10~15구 정도 제품') is the model refusing a size or a spec of a product on the
        # shelf: that product is not put back (golden missing-size-only-not-refused)
        spec_refused = any(not ask(pdict(), m)['families'] for m in missing)
        for w in unanswered(t, picks, missing, no):
            got = [l for l in lines if pd_fits(w, l['sku']) == 'yes' and not any(x in l['name'].replace(' ', '') for x in no)]
            if got and spec_refused: continue
            if got:
                ln = sorted(got, key=lambda l: (l['grade'] not in ('A', 'B'), l['grade']))[0]
                if all(ln['sku'] != p[0]['sku'] for p in picks): picks.append((ln, ln['units'][0]))
            elif len(missing) < 4: missing.append(w)
    # 11-27 06:18: 'that mackerel, I will take it, send the checkout' three times, and three times the clearance unit was
    # kept back because the words 'cheap' or 'today' were not in the message. In a follow-up message with intent buy the
    # customer has seen the unit's hours; the quote line says clearance and the hours again. Their own conditions still hold.
    picks, cond = keep_conditions(t + (' 떨이' if args.get('history') and d.get('intent') == 'buy' else ''), picks[:4])
    if cond: d['advice'] = cond
    # 11-30 05:25 (diagnosis agreed): 18 customers in 12 hours were handed a C checkout they had not asked for, 2 bought, and
    # 'C등급이라 찜찜' posts came every hour. When only C is left and the customer did not ask for cheap / clearance / C, one
    # line says so and asks; a 'yes' in the same conversation (history) gets the checkout as before.
    if picks and all(ln['grade'] == 'C' for ln, _ in picks) and not args.get('history') and not re.search(r'싸|저렴|떨이|할인|아무거나|C\s*등급|C급|등급\s*C', t):
        ln, u = picks[0]
        d['advice'] = (f"말씀하신 조건({ln['name'][:20]})으로는 지금 C등급만 있습니다(남은 기한 약 {u.get('hours')}시간, {int(u.get('price') or 0):,}크레딧). "
                       "원하시면 말씀해 주세요. 바로 결제서를 드립니다.")
        picks = []
    rpct, bought = regular_pct(args.get('claimed_from'))  # a returning customer
    # owner 11-30 08:10: a customer we wronged gets 'next time, more off' and the code keeps it (policy.price.apology_discount
    # {customer: {pct, until}}): the larger of it and the regular discount, never under the floor (discounts.price_of).
    try:
        ap = (json.load(open('policy.json', encoding='utf-8')).get('price', {}).get('apology_discount') or {}).get(str(args.get('claimed_from'))) or {}
        if ap and now < float(ap.get('until') or 0): rpct = max(rpct or 0, float(ap.get('pct') or 0))
    except Exception: pass
    cnotes, cseen = ([], set()) if dry or args.get('history') else care_for(args.get('claimed_from'), now)
    clines = care_lines(args.get('claimed_from'), cnotes, lines, next_open)
    epct, ename = town_event(kit)                         # payday / market day
    pct = 0
    if d.get('intent') == 'haggle' and not haggled:
        try: pct = max(0.0, min(5.0, float(d.get('haggle_pct') or 0)))
        except Exception: pct = 0
    # 12-01 (owner via diagnosis, 61 a day): 'no checkout before I confirm' on a first message -> terms only (checkout, replyform)
    # 12-02 (branch manager's #포장규격, diagnosis 20:0x): a bulk pack (dictionary) for a request that named no pack, count or size
    # is not reserved yet: the terms and 'N개 묶음 상품입니다. 이대로 결제서 드릴까요?' first (replyform), like confirm-first.
    bulk = bulk_unasked(t, picks, pdict()) if picks and not args.get('history') and flag_on('bulk_confirm_first') else 0
    c['hold_bulk'] = bulk
    c['hold_checkout'] = bool(picks and not args.get('history') and (CONFIRM_FIRST.search(t) or bulk))
    c.update(d=d, who=who, step=step, picks=picks, missing=missing, vip=vip, settled=settled, nth=nth, promo=promo, pct=pct,
             rpct=rpct, bought=bought, epct=epct, ename=ename, cnotes=cnotes, cseen=cseen, clines=clines)
    return None


NOT_WANT = re.compile(r'말고|빼고|원하지\s*않|싫|제외')
# 12-14 10:4x (diagnosis): 김옥선 asked three times whether the nuts have 설탕 or 꿀 in them ('설탕이나 꿀이 안 들어갔는지') and was
# told '설탕, 꿀: 지금 재고에 없습니다'; the forum count then showed 설탕 and 꿀 as the top missing items. An ingredient the customer
# asks to be absent is ruled out, not asked for (one-syllable words like 꿀 too, when the dictionary knows them).
NOT_IN = re.compile(r'안\s*들어|안\s*든|안\s*넣|들어\s*갔는지|들어\s*있지\s*않|첨가되지|없는\s*(?:게|걸|거|것)')
def ruled_out(t):
    """The product words a customer rules out: those before 말고 / 빼고 / 원하지 않 / 싫 / 제외 in the same clause, particle cut off."""
    out = set()
    for cl in re.split(r'[.?!\n]', str(t)):
        m = NOT_WANT.search(cl)
        if m:
            for tok in re.findall(r'[가-힣A-Za-z]{2,}', cl[:m.start()])[-3:]:
                w = re.sub(r'(이나|나|은|는|이|가|을|를|도|와|과|랑|이랑)$', '', tok)
                if len(w) >= 2 and (not pdict() or ask(pdict(), w)['families']): out.add(w)
        m = NOT_IN.search(cl)
        if m:
            for tok in re.findall(r'[가-힣A-Za-z]+', cl[:m.start()])[-3:]:
                w = re.sub(r'(이나|나|은|는|이|가|을|를|도|와|과|랑|이랑)$', '', tok)
                if w and (not pdict() or ask(pdict(), w)['families']): out.add(w)
    return out


def unanswered(t, picks, missing, no):
    """Product words of the message that no pick and no missing line answers (one name per word, the dictionary's)."""
    D = pdict(); have = set(missing)
    for ln, _ in picks: have |= set((D['skus'].get(ln['sku']) or {}).get('families') or []) | set((D['skus'].get(ln['sku']) or {}).get('group') or [])
    for m in missing: have |= ask(D, m)['families']
    near = lambda f: any(f in h or h in f for h in have if len(h) >= 2) or f in have
    out = []
    for tok in re.findall(r'[가-힣A-Za-z]+', str(t)):
        if re.search(r'(에|에서|으로|로|용|처럼|같은|보다|대신)$', tok): continue   # 상추에 곁들일, 찌개용: what it is for, not what they buy
        w0 = re.sub(r'(이나|나|은|는|이|가|을|를|도|와|과|랑|이랑|요)$', '', tok)
        if any(x in w0 for x in no): continue          # 연두부는 is ruled out; 두부 beside it is still asked for
        fams = ask(D, tok)['families']
        if not fams or any(near(f) for f in fams): continue
        name = max((f for f in fams if f in tok), key=len, default=min(fams, key=len))
        if name not in out: out.append(name)
    return out[:3]


def flag_on(name, safe=True):
    """hq/flags.json (13주차 4): read on every call; missing, broken or not a bool -> safe (confirm-first as it was: on)."""
    try:
        v = json.load(open('hq/flags.json', encoding='utf-8')).get(name)
        return v if isinstance(v, bool) else safe
    except Exception:
        return safe


PACK_SAID = re.compile(r"\d+\s*(개|병|팩|입|구|봉|캔|매|롤|kg|g|ml|l|리터)|묶음|박스|대용량|세트|한\s*팩|낱개|소량", re.I)


def bulk_unasked(t, picks, pd):
    """The pack count of the first pick when it is a bulk pack the customer did not ask for (no pack word, count or size, nor the
    product's own brand word in the text); else 0."""
    if not pd or not picks or PACK_SAID.search(t): return 0
    row = (pd.get('skus') or {}).get(picks[0][0].get('sku')) or {}
    if not row.get('bulk'): return 0
    brand = re.findall(r'[가-힣A-Za-z]{2,}', re.sub(r'\[[^\]]*\]|^\d+\.', '', str(row.get('name') or '')))[:1]
    if brand and brand[0] in t: return 0
    return int(row.get('units') or 0) or 0


_PD_T = {'skus': {'Gw': {'name': '[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩)', 'bulk': True, 'units': 6}}}
assert bulk_unasked('생수 있나요?', [({'sku': 'Gw'}, {})], _PD_T) == 6
assert bulk_unasked('생수 6병 묶음 있나요?', [({'sku': 'Gw'}, {})], _PD_T) == 0 and bulk_unasked('몽베스트 생수 주세요', [({'sku': 'Gw'}, {})], _PD_T) == 0


CONFIRM_FIRST = re.compile(r"결제서\s*(는|를|도)?\s*(아직\s*)?(발급|보내|주)\S*\s*(하지\s*)?말|확인\s*(전에는|전엔|되기\s*전|하기\s*전)|조건\s*(을\s*)?확인\s*(한\s*)?(뒤|후|전)|먼저\s*알려\s*주")
assert CONFIRM_FIRST.search('확인 전에는 결제서 발급하지 말아 주세요') and CONFIRM_FIRST.search('조건 확인 전에는 구매하지 않을게요') and not CONFIRM_FIRST.search('계란 20구 결제서 주세요')


def run(args, kit):
    return {'ok': True, 'tool': 'intake', 'has': ['understand']}
# retest

