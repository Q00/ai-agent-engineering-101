"""ROLLING_SALE round 25 (owner chat 2026-12-03 "3% for past buyers"). Sale side; adopted in the SAME transition as
forge_r25_loyalty.py (checkout tool v13 accepts a lower 'loyalty_price').
Who: a customer whose claimed name (A2A metadata.from, UNVERIFIED - owner was told) is a buyer of one of OUR settled
sales on the public ledger (hermes promo_tick -> round4_rolling_sale_v1/past_buyers.json, fresh within 2 h).
How much: 3% off (at least 1 credit), only on held/stock offers, and ONLY if price - shop fee stays above the unit's
floor (goods+gas, or goods for the r22 clearance SKUs); otherwise the normal price. Never below the floor.
 sale_native.py  loyalty_price_for(price, floor) = the single rule. gate(): data may carry 'loyalty_price'; held path
                 requires it == loyalty_price_for(issued, held floor) when loyalty=True (else absent), and signs that
                 price; other paths refuse it. native_sale passes loyalty through. Permit/guard/post_verify unchanged
                 (they bind g['price']).
 sale_service.py past_buyer(name); BUY: loyalty flag + loyalty_price in the tool args; journal records it;
                 chat facts show the past-buyer price to a past buyer.
Preimages == live: sale_native af4c1fd0316e6241, sale_service 5f8461927099ff9b (r24)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
(HERE / 'preserved_r24').mkdir(exist_ok=True)
for n, pre in (('sale_native.py', 'af4c1fd0316e6241'), ('sale_service.py', '5f8461927099ff9b')):
    assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith(pre), n
    shutil.copyfile(SALE / n, HERE / 'preserved_r24' / n)
    shutil.copyfile(SALE / n, HERE / 'staged' / n)

patch(HERE / 'staged' / 'sale_native.py', [
("""def warranty_for(u):
    return WARRANTY_GOODS_H if u.get('kind') == 'goods' else 0
""", """def warranty_for(u):
    return WARRANTY_GOODS_H if u.get('kind') == 'goods' else 0


LOYALTY_RATE = 0.03      # r25 owner chat "3% for past buyers"


def loyalty_price_for(price, floor):
    \"\"\"r25: the ONE rule. 3% off (>= 1 credit) if the shop's cash-in still beats the floor, else None.\"\"\"
    if type(price) is not int or type(floor) is not int:
        return None
    d = price - max(1, int(round(price * LOYALTY_RATE)))
    return d if d > 0 and d - maroo.fees(d)['shop'] > floor else None
"""),
("""            and set(args['data']) <= {'sku', 'qty'} and args['data'].get('qty', 1) == 1):""",
 """            and set(args['data']) <= {'sku', 'qty', 'loyalty_price'} and args['data'].get('qty', 1) == 1):     # r25"""),
("""def gate(root, inv, released, args, shop, now, clearance=None, held=None):""",
 """def gate(root, inv, released, args, shop, now, clearance=None, held=None, loyalty=False):"""),
("""        if not issued - maroo.fees(issued)['shop'] > held['floor']:
            raise Refuse('held_price_not_above_acquisition')
""", """        if not issued - maroo.fees(issued)['shop'] > held['floor']:
            raise Refuse('held_price_not_above_acquisition')
        lp = args['data'].get('loyalty_price')                                   # r25: past-buyer price
        if lp != (loyalty_price_for(issued, held['floor']) if loyalty else None):
            raise Refuse('loyalty_price_mismatch')
        if lp is not None:
            if not lp - maroo.fees(lp)['shop'] > held['floor']:
                raise Refuse('loyalty_price_not_above_floor')
            issued = lp
"""),
("""    if pf['bound_unit'] != u['unit']:
        raise Refuse('cost_bound_unit_mismatch')""", """    if 'loyalty_price' in args['data']:                                          # r25: held/stock offers only
        raise Refuse('loyalty_not_supported_for_offer')
    if pf['bound_unit'] != u['unit']:
        raise Refuse('cost_bound_unit_mismatch')"""),
("""def native_sale(toolbox, root, inv, released, args, shop, shop_address, now, clearance=None, held=None):""",
 """def native_sale(toolbox, root, inv, released, args, shop, shop_address, now, clearance=None, held=None, loyalty=False):"""),
("""    g = gate(root, inv, released, args, shop, now, clearance=clearance, held=held)""",
 """    g = gate(root, inv, released, args, shop, now, clearance=clearance, held=held, loyalty=loyalty)"""),
])

patch(HERE / 'staged' / 'sale_service.py', [
("""HELD_KINDS = {'production': 'held_market_resale', 'fixture': 'FIXTURE_held_market_resale'}
""", """HELD_KINDS = {'production': 'held_market_resale', 'fixture': 'FIXTURE_held_market_resale'}
PAST_BUYERS = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1/past_buyers.json')
PAST_BUYERS_MAX_AGE_S = 2 * 3600


def past_buyer(name, path=None, now=None):
    \"\"\"r25: claimed name (UNVERIFIED) is a buyer of one of our settled sales (public ledger, promo_tick).\"\"\"
    if not (isinstance(name, str) and 0 < len(name) <= 60):
        return False
    try:
        st = json.loads(Path(path or PAST_BUYERS).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    now = time.time() if now is None else now
    b = st.get('buyers') if isinstance(st, dict) else None
    return (isinstance(b, dict) and type(st.get('updated_at')) in (int, float) and now - st['updated_at'] < PAST_BUYERS_MAX_AGE_S
            and type(b.get(name)) is int and b[name] >= 1)
"""),
("""            sargs = {'task_id': task, 'data': {'sku': act['sku']}}
            try:
                sn.gate(self.root, inv, {act['sku']: unit}, sargs, self.shop, self.clock(),
                        clearance=self._clearance(act), held=self._held(act))           # dry-run before claim""",
 """            sargs = {'task_id': task, 'data': {'sku': act['sku']}}
            loyal = past_buyer(a.get('claimed_from'))                         # r25: 3% for past buyers (owner chat)
            try:
                hterms = self._held(act)
                lp = sn.loyalty_price_for(hterms['price'], hterms['floor']) if (loyal and hterms) else None
                if lp is not None:
                    sargs['data']['loyalty_price'] = lp
                sn.gate(self.root, inv, {act['sku']: unit}, sargs, self.shop, self.clock(),
                        clearance=self._clearance(act), held=hterms, loyalty=loyal)   # dry-run before claim"""),
("""            self._journal('PRESIGN', task, act, cost=cost, buyer_claim_unverified=a.get('claimed_from'))""",
 """            self._journal('PRESIGN', task, act, cost=cost, buyer_claim_unverified=a.get('claimed_from'),
                          loyalty_price=sargs['data'].get('loyalty_price'))              # r25"""),
("""                                   self.box.ctx['addresses']['shop'], self.clock(), clearance=self._clearance(act),
                                   held=self._held(act))""",
 """                                   self.box.ctx['addresses']['shop'], self.clock(), clearance=self._clearance(act),
                                   held=self._held(act), loyalty=loyal)"""),
("""            self._journal('SIGNED', task, act, jwt_sha256=jsha, deadline=v['gate']['deadline'])""",
 """            self._journal('SIGNED', task, act, jwt_sha256=jsha, deadline=v['gate']['deadline'],
                          signed_price=v['gate']['price'], loyalty_price=sargs['data'].get('loyalty_price'))   # r25"""),
("""                 **life(v), **({'price_note': price_note} if price_note else {})) for v in offs],""",
 """                 **life(v), **({'price_note': price_note} if price_note else {}), **loyal_fact(v)) for v in offs],"""),
("""        inv_units = {}                               # r15: real unit expiry from the fresh authenticated inventory""",
 """        loyal = past_buyer(a.get('claimed_from'))    # r25: a past buyer sees the past-buyer price

        def loyal_fact(v):
            if not loyal:
                return {}
            lp = sn.loyalty_price_for(v['price'], (v.get('price_source') or {}).get('floor_credits'))
            if lp is None:
                return {'past_buyer_note': '다시 와 주셔서 감사합니다. 이 상품은 이미 원가 수준이라 단골 할인을 더 못 드립니다'}
            return {'past_buyer_price_credits': lp,
                    'past_buyer_note': '다시 와 주셔서 감사합니다. 단골 3%% 할인가 %d크레딧으로 결제서를 드립니다' % lp}
        inv_units = {}                               # r15: real unit expiry from the fresh authenticated inventory"""),
])
for n in ('sale_native.py', 'sale_service.py'):
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
