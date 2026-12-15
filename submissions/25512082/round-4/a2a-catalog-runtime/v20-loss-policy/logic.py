"""egg_catalog_reply v20 = v19 unchanged + (A) policy-based loss sales + (B) a mixed "paid item + new item" request
(PROPOSAL, sandbox only, not deployed).

A) checkout v10 accepts a loss-sale approval only for 3 hard-coded units (LOSS_CANDIDATES, MAX_LOSS_CAP 1000). In v20's
   private copies of checkout v10 (the one v19's own fast path uses AND the one in the v17 chain v19 wraps) only two
   functions are replaced; the approvals FILE FORMAT is v10's (FIELDS, version 1, validity <= 7 days, fail closed):
   - parse_approvals: any unit may have an entry; the 3 legacy units keep v10's rule (0 < max_loss <= 1000).
   - exception_for: the 3 legacy units exactly as v10 (their own max_loss). Any other unit: the allowed internal loss is
     min(entry.max_loss, policy_cap - GAS) where policy_cap is computed now, at the commit call, from the CERTIFIED
     inventory row (cost, expires_at); if that is <= 0 the normal profit rule applies.
       policy (user-approved), on REAL net = price - price//100 - 210 - cost - 205 (gas); loss = -real net:
         food (expires_at present), hours h to invoice cutoff (expires_at - 3600 - now):
           h > 24 -> no loss; 12 < h <= 24 -> 5 % of cost; 6 < h <= 12 -> 10 %; 3 < h <= 6 -> 20 %; 0 < h <= 3 -> 30 %;
           h <= 0 -> never signs (v7 'invoice cutoff reached').
         non-food (no expires_at): 12 % of cost.
       percentages are floor(cost * pct / 100) credits. checkout's internal net excludes gas, so the internal loss
       allowed is policy_cap - 205 (real loss <= policy_cap  <=>  internal net >= 205 - policy_cap).
     entry.max_loss keeps v10's meaning: the largest INTERNAL loss (price - price//100 - 210 - cost, gas excluded).
   Everything else is v10 -> v9 -> v7 unchanged: entry unit+sku+exact price, card price == request (available_listing),
   certified unit, approval window, cutoff, one signature per unit and per confirmation, vault, journal. A new price is a
   new card price + new entry; the cap is always evaluated on the final price against the certified cost.
B) "냄비 세트 결제서는 이미 buy로 결제 완료했어요. 시장 결제 기록상 29,900크레딧 결제됐습니다. ... 프라이팬 IH 24cm B등급
   14,900크레딧 결제서를 보내 주세요." (이연정 12/09 21:47) named two amounts, so v19 and checkout v9 ('names another
   price') could not sign. v20 removes the sentences that only report a payment of an item THIS buyer bought and that is
   SETTLED in reservation-state.json (phase 'settle', events[unit] kind 'settle' with data.buyer == buyer, data.unit ==
   unit, data.amount == the reservation price), and only when those sentences name that item (v13 names_item or v16
   matches) AND its exact amount, and contain no other amount, grade, product word or checkout request. The rest of the
   message then goes through v19's fast path unchanged (exact single item, all checks). The inbox keeps the ORIGINAL text
   plus the view given to checkout ('confirmation_view'). Anything else: v19 exactly as today.
"""
import re
from hashlib import sha256
from pathlib import Path

_V19 = Path('a2a-catalog-runtime/v19-exact-checkout/logic.py')
if sha256(_V19.read_bytes()).hexdigest() != '8941ef17974368dfb6200b30199f5a19bbe8957681b78cdb7fe8dd353d9639b7':
    raise ValueError('v19 source digest mismatch')
_v19 = {'__name__': 'egg_catalog_reply_v19'}
exec(compile(_V19.read_bytes(), str(_V19), 'exec'), _v19)

GAS = 205
NONFOOD_PCT = 12
FOOD_TIERS = ((3, 30), (6, 20), (12, 10), (24, 5))      # (hours to invoice cutoff at most, % of cost)
PAID = re.compile(r'결제\s*(?:완료|했|됐|되었|끝)|지불\s*(?:완료|했)|buy\s*로|구매\s*완료|정산\s*(?:완료|됐|되었)')


def policy_cap(row, now):
    """Largest REAL loss (fee and gas included) the policy allows for this certified unit now; 0 = none, None = never."""
    cost, exp = int(row['cost']), row.get('expires_at')
    if exp is None:
        return cost * NONFOOD_PCT // 100
    hours = (exp - 3600 - now) / 3600
    if hours <= 0:
        return None
    return next((cost * pct // 100 for limit, pct in FOOD_TIERS if hours <= limit), 0)


def patch(co):
    """Replace parse_approvals / exception_for in ONE private checkout v10 copy (idempotent). The v10 functions resolve
    names in the dict their source was exec'd into (load_approvals.__globals__), which v12's co() copied; both change."""
    g10 = co['load_approvals'].__globals__
    if g10.get('_v20'):
        return g10
    co = g10
    legacy, fields, cap, validity = co['LOSS_CANDIDATES'], co['FIELDS'], co['MAX_LOSS_CAP'], co['MAX_VALIDITY']
    v10_exception = co['exception_for']

    def parse_approvals(text):
        import json
        doc = json.loads(text)
        if type(doc) is not dict or set(doc) != {'version', 'approvals'} or doc['version'] != 1 or type(doc['approvals']) is not list:
            raise ValueError('approvals: top level must be {"version": 1, "approvals": [...]}')
        out = {}
        for e in doc['approvals']:
            if type(e) is not dict or set(e) != set(fields) or any(type(e[k]) is not t for k, t in fields.items()):
                raise ValueError('approvals: each entry needs exactly ' + ', '.join(fields))
            if e['unit'] in out:
                raise ValueError(f"approvals: duplicate entry for {e['unit']}")
            if not (0 < e['max_loss'] <= (cap if e['unit'] in legacy else e['max_loss'])) or e['price'] <= 0 or not e['approved_by'].strip():
                raise ValueError('approvals: price > 0, max_loss > 0 (legacy units <= cap) and approved_by required')
            if not (e['approved_at'] < e['expires_at'] <= e['approved_at'] + validity):
                raise ValueError('approvals: expires_at must be after approved_at and within the maximum validity')
            out[e['unit']] = e
        return out

    def exception_for(args, units, now, approvals):
        unit = args.get('unit')
        if unit in legacy:
            return v10_exception(args, units, now, approvals)          # the 3 individually approved units: v10 as is
        ap = approvals.get(unit)
        if (ap is None or args.get('sku') != ap['sku'] or type(args.get('price')) is not int or args['price'] != ap['price']
                or not ap['approved_at'] <= now < ap['expires_at']):
            return units, None
        rows = [u for u in units if u.get('unit') == unit and u.get('sku') == ap['sku']]
        if len(rows) != 1:
            return units, None
        real = policy_cap(rows[0], now)
        allowed = min(ap['max_loss'], real - GAS) if real else 0
        if allowed <= 0:
            return units, None                                      # normal profit rule (or v7 refuses past cutoff)
        eff = dict(rows[0], cost=int(rows[0]['cost']) - allowed)
        return [eff if u is rows[0] else u for u in units], dict(ap, max_loss=allowed)

    g10.update(parse_approvals=parse_approvals, exception_for=exception_for, _v20=True)
    return g10


def install():
    for co in (_v19['chain']()['v12']['co'](), _v19['_v17']['_v16']['_v15']['_v13']['_v12']['co']()):
        g10 = patch(co)
        co.update(parse_approvals=g10['parse_approvals'], exception_for=g10['exception_for'])   # the copy, for readers


def settled(buyer, state):
    """Units this buyer bought that are settled: journal phase 'settle' + matching settle event (buyer, unit, amount)."""
    out = []
    for unit, e in state.get('units', {}).items():
        ev = (state.get('events') or {}).get(unit) or {}
        d = ev.get('data') or {}
        if (e.get('phase') == 'settle' and e.get('buyer') == buyer and ev.get('kind') == 'settle' and d.get('buyer') == buyer
                and d.get('unit') == unit and type(d.get('amount')) is int and d['amount'] == e.get('price')):
            out.append(dict(unit=unit, sku=e.get('sku'), grade=e.get('grade'), price=e['price'],
                            name=d.get('name') or (e.get('listing') or {}).get('name') or ''))
    return out


def paid_view(text, buyer, state, card):
    """The message without the sentences that only report this buyer's SETTLED purchase, or None (nothing proven)."""
    p = _v19['chain']()
    v9, v13, v15, v16 = p['v12']['co']()['_v9'], p['v13'], p['v15'], p['v16']
    mine = settled(buyer, state)
    if not mine or not PAID.search(text):
        return None
    amounts = {s['price'] for s in mine}
    grades = {s['grade'] for s in mine}
    own = set().union(*(v16['words'](s['name']) for s in mine))
    other_words = {w for q in card.get('products', []) if q.get('sku') not in {s['sku'] for s in mine}
                   for w in v16['words'](q.get('name')) if not any(w in o for o in own)}
    sentences = [s for s in re.split(r'(?<=[.!?\n])', text) if s.strip()]
    drop = [s for s in sentences if (PAID.search(s) or v9['amounts'](s) & amounts)
            and {a for a in v9['amounts'](s) if a >= 1000} <= amounts and set(v13['GRADE'].findall(s)) <= grades
            and not v15['REQUEST'].search(s) and not any(w in s for w in other_words)]
    told = ''.join(drop)
    proof = [s for s in mine if s['price'] in v9['amounts'](told) and (not v13['GRADE'].findall(told) or s['grade'] in v13['GRADE'].findall(told))
             and (v13['names_item'](told, s) or v16['matches'](told, {'name': s['name'], 'category': ''}))]
    if not drop or not proof:
        return None
    rest = ''.join(s for s in sentences if s not in drop).strip()
    if not rest or {a for a in v9['amounts'](rest) if a >= 1000} & amounts:
        return None
    return rest


def mixed(args, kit, now=None, api=None, units=None, talk=None):
    """B: v19's fast path on the view without the settled-purchase report; None -> v19 decides as today."""
    text, buyer = args.get('text'), args.get('claimed_from')
    if not isinstance(text, str) or not isinstance(buyer, str) or args.get('data') or not PAID.search(text):
        return None                          # pure text check first: no file access for other messages
    p = _v19['chain']()
    v11 = p['v11']
    api = v11['_api']() if api is None else api
    view = paid_view(text, buyer, api['journal'](), api['read_json']('card.json'))
    if view is None:
        return None
    record, held = v11['record'], []
    v11['record'] = held.append              # recorded below only when signed; otherwise v19 records as today
    try:
        out = _v19['fast'](dict(args, text=view), kit, now=now, api=api, units=units, talk=talk)
    finally:
        v11['record'] = record
    if not (isinstance(out, dict) and out.get('data')):
        return None                          # nothing signed: v19 decides the original message exactly as today
    for row in held:                         # the buyer's original words, plus the view checkout confirmed
        _v19['keep'](v11, dict(row, text=text[:800], confirmation_view=row.get('text')))
    return out


def run(args, kit):
    if args.get('mode') == 'preflight':
        return _v19['run'](args, kit)
    try:
        install()
    except Exception:
        return {'defer': True}               # loss policy not installed: the model answers, nothing signs on stale rules
    try:
        out = mixed(args, kit)
        if out:
            return out
    except Exception:
        pass
    return _v19['run'](args, kit)
