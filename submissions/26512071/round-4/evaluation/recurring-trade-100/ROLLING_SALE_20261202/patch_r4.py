"""Round 4: held floor = goods cost + gas (storage backlog sunk, owner chat "Yes, sunk cost") + promo-post RPC."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from patchlib import patch


def edit(name, pairs):
    p = HERE / name
    s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        assert s.count(a) == 1, (name, a[:80], s.count(a))
        s = s.replace(a, b)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    print('edited', name, len(pairs))


patch(HERE / 'staged' / 'sale_service.py', [
("""_HELD_SRC_KEYS = {'kind', 'receipt_id', 'unit_id', 'decision_raw_sha256', 'resale_credits', 'acquisition_credits',
                  'gas_credits', 'floor_credits', 'registry_price', 'consumer'}""",
 """_HELD_SRC_KEYS = {'kind', 'receipt_id', 'unit_id', 'decision_raw_sha256', 'resale_credits', 'acquisition_credits',
                  'goods_credits', 'gas_credits', 'floor_credits', 'registry_price', 'consumer'}
# AUTOBUY_SUNK_20261202: the shop's storage backlog paid with a lot is sunk (owner chat "Yes, sunk cost"): a held
# unit's floor is its goods cost (fresh inventory `cost`, <= the paid total) + the signed gas bound."""),
("""                  and all(type(src.get(k)) is int for k in ('receipt_id', 'unit_id', 'resale_credits', 'acquisition_credits',
                                                            'gas_credits', 'floor_credits', 'registry_price'))
                  and _sha64(src.get('decision_raw_sha256')) and src['resale_credits'] == o['price'] == src['registry_price']
                  and src['acquisition_credits'] > 0 and src['gas_credits'] >= 0
                  and src['floor_credits'] == src['acquisition_credits'] + src['gas_credits'])""",
 """                  and all(type(src.get(k)) is int for k in ('receipt_id', 'unit_id', 'resale_credits', 'acquisition_credits',
                                                            'goods_credits', 'gas_credits', 'floor_credits', 'registry_price'))
                  and _sha64(src.get('decision_raw_sha256')) and src['resale_credits'] == o['price'] == src['registry_price']
                  and 0 < src['goods_credits'] <= src['acquisition_credits'] and src['gas_credits'] >= 0
                  and src['floor_credits'] == src['goods_credits'] + src['gas_credits'])"""),
("""        if (act.get('price_source') or {}).get('kind') in HELD_KINDS.values():
            terms = held_terms(act, self.root, self.mode, self.clock())
            pf = sn.price_facts(self.root, act['sku'], unit, act['grade'], self.clock())""",
 """        if (act.get('price_source') or {}).get('kind') in HELD_KINDS.values():
            terms = held_terms(act, self.root, self.mode, self.clock())
            if mine[0].get('cost') != act['price_source'].get('goods_credits'):
                raise sn.Refuse('held_goods_cost_drift')                 # fresh inventory goods cost == listed basis
            pf = sn.price_facts(self.root, act['sku'], unit, act['grade'], self.clock())"""),
])

edit('rolling.py', [
("""        price = decision.get('resale_credits')
        gas = -(-(int(total) - int(value)) // (10 ** 15))
        floor = int(credits) + gas""",
 """        price = decision.get('resale_credits')
        gas = -(-(int(total) - int(value)) // (10 ** 15))
        goods = u.get('cost')                                     # storage backlog paid with the lot is sunk
        if type(goods) is not int or not 0 < goods <= int(credits):
            skipped[unit] = 'goods_cost_unknown'; continue
        floor = goods + gas"""),
("""                                        'acquisition_credits': int(credits), 'gas_credits': gas, 'floor_credits': floor,""",
 """                                        'acquisition_credits': int(credits), 'goods_credits': goods, 'gas_credits': gas,
                                        'floor_credits': floor,"""),
])

patch(HERE / 'staged' / 'decision_transport_launch.py', [
("""                    '../ROLLING_SALE_20261202/rolling_select.py')""",
 """                    '../ROLLING_SALE_20261202/rolling_select.py',
                    '../ROLLING_SALE_20261202/promo.py')"""),
("""    def forum(self, op):""",
 """    def promo(self, body):
        \"\"\"User-approved promotion (2026-12-02): fixed ROLLING_SALE_20261202/promo.py; text only from the open sale phase.\"\"\"
        import importlib.util
        path = HERE.parent / 'ROLLING_SALE_20261202' / 'promo.py'
        pm = sys.modules.get('rolling_promo')
        if pm is None or Path(pm.__file__).resolve() != path.resolve():
            spec = importlib.util.spec_from_file_location('rolling_promo', path)
            pm = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(pm)
            sys.modules['rolling_promo'] = pm
        return pm.post(self, body)

    def forum(self, op):"""),
("""        elif op == 'decide' and method == 'POST' and args == {}:""",
 """        elif op == 'promo-post' and method == 'POST' and not scope.get('query_string'):
            code, out = await run_in_threadpool(self.service.promo, args)    # body validated in promo.post
        elif op == 'decide' and method == 'POST' and args == {}:"""),
])

edit('test_rolling_start.py', [
("""                              'resale_credits': 9900, 'acquisition_credits': 5860, 'gas_credits': 1022, 'floor_credits': 6882,""",
 """                              'resale_credits': 9900, 'acquisition_credits': 5860, 'goods_credits': 5860, 'gas_credits': 1022,
                              'floor_credits': 6882,"""),
])
