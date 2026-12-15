"""ROLLING_SALE round 22b (same owner decision as r22, "2안 상품값까지 할인").
First r22 adoption (12:15) was REFUSED by the sale-side activation check (sale_service: held offer
floor_credits must == goods_credits + gas_credits), so the actor did not start; rolled back at 12:16 (shop down ~1 min).
This patch lets the SAME three SKUs, until the SAME OWNER_CLEARANCE_UNTIL as staged rolling_select/rolling, use
floor_credits == goods_credits (gas waived). Every other check (gas == actual gas in held_terms, price - fee > floor in
the activation check and in the gate) is unchanged. Preimage == live sale_service f94dc4801fd984d0 (r19b)."""
import hashlib, re, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201' / 'sale_service.py'
ST = HERE / 'staged' / 'sale_service.py'
assert hashlib.sha256(LIVE.read_bytes()).hexdigest().startswith('f94dc4801fd984d0')
rs = (HERE / 'staged' / 'rolling_select.py').read_text(encoding='utf-8')
SKUS = re.search(r"^OWNER_CLEARANCE_SKUS = (\(.*\))$", rs, re.M).group(1)
UNTIL = int(re.search(r"^OWNER_CLEARANCE_UNTIL = (\d+)$", rs, re.M).group(1))
(HERE / 'preserved_r21').mkdir(exist_ok=True)
shutil.copyfile(LIVE, HERE / 'preserved_r21' / 'sale_service.py')
shutil.copyfile(LIVE, ST)

patch(ST, [
("""HELD_KINDS = {'production': 'held_market_resale', 'fixture': 'FIXTURE_held_market_resale'}
""", """HELD_KINDS = {'production': 'held_market_resale', 'fixture': 'FIXTURE_held_market_resale'}
# r22 owner clearance (owner chat 2026-12-03 "2안 상품값까지 할인"): == staged rolling_select / rolling constants.
OWNER_CLEARANCE_SKUS = %s
OWNER_CLEARANCE_UNTIL = %d


def owner_goods_floor(sku, now=None):
    return sku in OWNER_CLEARANCE_SKUS and (time.time() if now is None else now) < OWNER_CLEARANCE_UNTIL
""" % (SKUS, UNTIL)),
("""                  and src['floor_credits'] == src['goods_credits'] + src['gas_credits'])""",
 """                  and src['floor_credits'] == src['goods_credits'] + (
                      0 if owner_goods_floor(o['sku']) else src['gas_credits']))     # r22: owner clearance"""),
])
print('staged sale_service', hashlib.sha256(ST.read_bytes()).hexdigest()[:16], SKUS, UNTIL)
