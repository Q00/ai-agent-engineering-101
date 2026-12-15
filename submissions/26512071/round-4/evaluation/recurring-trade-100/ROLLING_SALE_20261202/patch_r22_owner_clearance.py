"""ROLLING_SALE round 22 (owner chat 2026-12-03: "정리 방법 보여줘" -> picked "2안 상품값까지 할인").
Storage is charged on goods at 12%/day of goods cost and goods lose a grade every 48 h; 책상 G02a83f63, 교정장치 세척제
G9cb0dff4 and 키친타올 걸이 G0026722f have no market demand. Owner-approved clearance: for these three SKUs only, the
floor drops from (goods + gas) to goods cost alone (the owner accepts losing the gas, ~852 credits/unit), for 72 h.
The Market AI still picks every price inside [min_price(floor), r18 band]; validate() and every sale-side gate keep
enforcing price - fee > floor, so nothing sells below the goods cost. After OWNER_CLEARANCE_UNTIL, the old floor is back.
Patches STAGED rolling_select.py (selection facts floor) and rolling.py (held_offers floor) identically.
Preimages == live: rolling_select 947083a2811af9fc, rolling 87f38e3b4288051b."""
import hashlib, shutil, time
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
UNTIL = int(time.time()) + 72 * 3600
SKUS = ('G02a83f63', 'G9cb0dff4', 'G0026722f')
(HERE / 'preserved_r21').mkdir(exist_ok=True)
for n, pre in (('rolling_select.py', '947083a2811af9fc'), ('rolling.py', '87f38e3b4288051b')):
    live = HERE / n
    assert hashlib.sha256(live.read_bytes()).hexdigest().startswith(pre), n
    shutil.copyfile(live, HERE / 'preserved_r21' / n)
    shutil.copyfile(live, HERE / 'staged' / n)

BLOCK = """
# r22 owner clearance (owner chat 2026-12-03 "2안 상품값까지 할인"): floor = goods cost only (gas waived) for these SKUs.
OWNER_CLEARANCE_SKUS = %r
OWNER_CLEARANCE_UNTIL = %d


def owner_goods_floor(sku, now=None):
    return sku in OWNER_CLEARANCE_SKUS and (time.time() if now is None else now) < OWNER_CLEARANCE_UNTIL
""" % (SKUS, UNTIL)

patch(HERE / 'staged' / 'rolling_select.py', [
("""def floor_for(root, u):
    \"\"\"-> (floor_credits, basis dict).\"\"\"
""", BLOCK.lstrip('\n') + """

def floor_for(root, u):
    \"\"\"-> (floor_credits, basis dict).\"\"\"
    if owner_goods_floor(u.get('sku')):                # r22: owner clearance, goods cost only
        if not (type(u.get('cost')) in (int, float) and u['cost'] > 0):
            raise ValueError('cost_unknown')
        return int(math.ceil(u['cost'])), {'kind': 'owner_clearance_goods_only', 'cost': u['cost'],
                                           'until': OWNER_CLEARANCE_UNTIL}
"""),
("""    gas = gas_share(actual_gas_credits(root, m[0][2], m[0][0], m[0][1]), m[0][3])   # r11 actual fee, r13 lot split
    return u['cost'] + gas, {'kind': 'held_goods_plus_signed_gas', 'goods': u['cost'], 'gas_credits': gas}""",
 """    gas = gas_share(actual_gas_credits(root, m[0][2], m[0][0], m[0][1]), m[0][3])   # r11 actual fee, r13 lot split
    if owner_goods_floor(u.get('sku')):                # r22: owner clearance, gas waived
        return u['cost'], {'kind': 'owner_clearance_goods_only', 'goods': u['cost'], 'gas_credits_waived': gas,
                           'until': OWNER_CLEARANCE_UNTIL}
    return u['cost'] + gas, {'kind': 'held_goods_plus_signed_gas', 'goods': u['cost'], 'gas_credits': gas}"""),
])

patch(HERE / 'staged' / 'rolling.py', [
("""import hashlib, json, os, secrets, sqlite3
""", """import hashlib, json, os, secrets, sqlite3, time
"""),
("""def held_offers(root, inv, names, now, state_dir, held_kind, selections=None):""",
 BLOCK.lstrip('\n') + """

def held_offers(root, inv, names, now, state_dir, held_kind, selections=None):"""),
("""        floor = goods + gas
""", """        floor = goods if owner_goods_floor(sku, now) else goods + gas      # r22 owner clearance: gas waived
"""),
])
for n in ('rolling_select.py', 'rolling.py'):
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
print('OWNER_CLEARANCE_UNTIL', UNTIL, time.strftime('%m-%d %H:%M KST', time.gmtime(UNTIL + 9 * 3600)))
