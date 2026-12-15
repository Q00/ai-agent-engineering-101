"""ROLLING_SALE round 43 (owner chat 2026-12-07 "매입가로 바꿔"). 18:49 the Market AI re-priced G39d63940 (paid 13,126 for
1 unit) at 5,934: the held floor was the market inventory `cost` (4,812) + gas, because AUTOBUY_SUNK_20261202 treated
the paid total above goods cost as sunk. Owner now: the floor is what we PAID. For every held unit:
    goods = max(inventory cost, ceil(paid lot credits / units in the lot))      floor = goods + gas (unchanged form)
in BOTH rolling.held_offers (activation build/renew) and rolling_select.held_floor (Market AI selection facts), so the
sale_service binding (floor == goods + gas, 0 < goods <= acquisition) is unchanged. r22 owner-clearance SKUs keep their
goods-only rule. Preimages: rolling 4b779deb600fe3e4, rolling_select e7863c3401a764b8."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
PRE = {'rolling.py': '4b779deb600fe3e4', 'rolling_select.py': 'e7863c3401a764b8'}
(HERE / 'preserved_r42').mkdir(exist_ok=True)
for n, h in PRE.items():
    assert hashlib.sha256((HERE / n).read_bytes()).hexdigest().startswith(h), n
    shutil.copyfile(HERE / n, HERE / 'preserved_r42' / n)
    shutil.copyfile(HERE / n, HERE / 'staged' / n)

patch(HERE / 'staged' / 'rolling.py', [
("""        if type(goods) is not int or not 0 < goods <= int(credits):
            skipped[unit] = 'goods_cost_unknown'; continue
""", """        if type(goods) is not int or not 0 < goods <= int(credits):
            skipped[unit] = 'goods_cost_unknown'; continue
        goods = max(goods, -(-int(credits) // max(1, n)))         # r43 owner "매입가로 바꿔": floor = paid unit price
"""),
])
patch(HERE / 'staged' / 'rolling_select.py', [
("""    return u['cost'] + gas, {'kind': 'held_goods_plus_signed_gas', 'goods': u['cost'], 'gas_credits': gas}
""", """    goods = max(u['cost'], -(-(m[0][0] // 10 ** 15) // max(1, m[0][3])))   # r43 owner "매입가로 바꿔": paid unit price
    return goods + gas, {'kind': 'held_paid_plus_signed_gas', 'goods': goods, 'inventory_cost': u['cost'], 'gas_credits': gas}
"""),
])
for n in PRE:
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
