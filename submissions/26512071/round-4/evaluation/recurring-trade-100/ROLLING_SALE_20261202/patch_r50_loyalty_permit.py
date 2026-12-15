"""ROLLING_SALE round 50 (owner chat 2026-12-09 "checkout_failed 원인 찾아서 고쳐").
Root cause: r25 past-buyer price (3% off) was never signable. The gate issues permit.price = loyalty price, the native
tool signs at that price, but SaleRuntime.permit_open (HoldBridge, the last check before the SDK signer) only accepted
permit.price == offer price -> the request fell through to the HOLD signer -> PermissionError -> native tool masked it
as 'checkout_failed' (12-09 01:41 G14707899 19400 vs 20000; 18:04 G767d2314 5023 vs 5178; both RESERVED, no JWT).
Fix: permit_open also accepts exactly sn.loyalty_price_for(offer price, held floor) for held/stock offers (the same one
rule the gate enforces; it already requires cash-in > floor, so never below cost). Nothing else changes.
Preimage == live sale_service f03e7e73ccf34d96."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
n = 'sale_service.py'
(HERE / 'preserved_r49').mkdir(exist_ok=True)
assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith('f03e7e73ccf34d96'), n
shutil.copyfile(SALE / n, HERE / 'preserved_r49' / n)
shutil.copyfile(SALE / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""        now = self.clock()
        return any(permit.sku == v['sku'] and permit.unit == v['unit'] and permit.price == v['price']
                   and permit.grade == v['grade'] and permit.shop_url == v['shop_url'] and now < v['not_after']
                   for v in offers_of(self.activation))
""", """        now = self.clock()
        return any(permit.sku == v['sku'] and permit.unit == v['unit'] and self._permit_price_ok(permit.price, v)
                   and permit.grade == v['grade'] and permit.shop_url == v['shop_url'] and now < v['not_after']
                   for v in offers_of(self.activation))

    def _permit_price_ok(self, price, v):
        \"\"\"r50: the offer price, or exactly the r25 past-buyer price of that offer (same rule as the gate).\"\"\"
        if price == v['price']:
            return True
        try:
            h = self._held(v)
            lp = sn.loyalty_price_for(v['price'], h['floor']) if h is not None else None
            return lp is not None and price == lp
        except Exception:
            return False
"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
