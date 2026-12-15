"""ROLLING_SALE round 10 (owner chat 2026-12-02 "등급별로 바꿔"): price by the unit that is actually sold next.
The frozen issuer sells ONE registry price per SKU and always hands out the FIRST qualifying inventory unit
(sale_native.issuer_first_unit). So per-grade pricing = the sealed Market AI selection covers ONLY that next unit, with
ITS OWN floor (e.g. 총각김치 C: goods 4,133 + gas, not the B unit's 7,4xx). The other units of the SKU wait (renew's
harmonize drops units whose price differs from the next unit) and get their own selection when they become next.
Patches STAGED rolling_select (facts) and writes renew_r10.py next to the live renew.py (same unit set on both sides, so
the selection cache stays reusable)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
W = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
LIVE_RS, ST_RS = HERE / 'rolling_select.py', HERE / 'staged' / 'rolling_select.py'
assert hashlib.sha256(LIVE_RS.read_bytes()).hexdigest().startswith('8f6633b741943418')
assert hashlib.sha256((W / 'renew.py').read_bytes()).hexdigest().startswith('522be6d3ec77ce9f')
(HERE / 'preserved_r9').mkdir(exist_ok=True)
shutil.copyfile(LIVE_RS, HERE / 'preserved_r9' / 'rolling_select.py')
shutil.copyfile(W / 'renew.py', HERE / 'preserved_r9' / 'renew.py')
shutil.copyfile(LIVE_RS, ST_RS)
shutil.copyfile(W / 'renew.py', W / 'renew_r10.py')

patch(ST_RS, [
("""    if not units or any(u.get('grade') not in ('A', 'B', 'C') for u in units):
        raise ValueError('no_sellable_stock_unit')
    floors = {u['unit']: (floor_for(root, u) if mode == 'stock' else held_floor(root, u)) for u in units}
""", """    if not units or any(u.get('grade') not in ('A', 'B', 'C') for u in units):
        raise ValueError('no_sellable_stock_unit')
    units = next_unit_only(root, inv, sku, units, now)  # r10 (owner chat "등급별로 바꿔"): price the unit sold next
    floors = {u['unit']: (floor_for(root, u) if mode == 'stock' else held_floor(root, u)) for u in units}
"""),
("""def held_floor(root, u):
""", """def next_unit_only(root, inv, sku, units, now):
    \"\"\"r10: of several units of one SKU keep only the one the frozen issuer hands out next (its own grade/floor).
    Unchanged when that unit is not among `units` (e.g. it is a held unit while these are stock units).\"\"\"
    if len(units) < 2:
        return units
    import sale_native as sn
    first = sn.issuer_first_unit(root, inv, sku, OWN_SHOP, now)
    return [u for u in units if u.get('unit') == first] or units


def held_floor(root, u):
"""),
])

patch(W / 'renew_r10.py', [
("""def stock_offers(ss, rl, inv, now, cur, exclude, allow_rpc=True):
""", """def next_only(by, inv, now):
    \"\"\"r10 (owner chat "등급별로 바꿔"): same rule as rolling_select.next_unit_only -> identical unit sets both sides.\"\"\"
    import sale_native as sn
    out = {}
    for sku, us in by.items():
        first = sn.issuer_first_unit(ROOT, inv, sku, sn.SHOP if hasattr(sn, 'SHOP') else 'kimchyoungman', now)
        out[sku] = [first] if len(us) > 1 and first in us else us
    return out


def stock_offers(ss, rl, inv, now, cur, exclude, allow_rpc=True):
"""),
("""            by.setdefault(u['sku'], []).append(u['unit'])
    sels, skipped = selections(rs, by, now, allow_rpc)
    offers, sk = rl.stock_offers(""", """            by.setdefault(u['sku'], []).append(u['unit'])
    sels, skipped = selections(rs, next_only(by, inv, now), now, allow_rpc)
    offers, sk = rl.stock_offers("""),
("""    by = {s: us for s, us in by.items() if s not in other}
    sels, _ = selections(rs, by, now, allow_rpc)
""", """    by = {s: us for s, us in by.items() if s not in other}
    sels, _ = selections(rs, next_only(by, inv, now), now, allow_rpc)
"""),
])
for p in (ST_RS, W / 'renew_r10.py'):
    print(p.name, hashlib.sha256(p.read_bytes()).hexdigest()[:16])
