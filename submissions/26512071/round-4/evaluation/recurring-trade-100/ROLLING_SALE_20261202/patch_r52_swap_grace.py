"""ROLLING_SALE round 52 (owner chat 2026-12-14 "결제 실패 문제도 고쳐").
Root cause: 12-10 20:12:44 PRESIGN G18ec050a (15,322) on activation A; at 20:12:44-45 renew adopted activation B (rotation
dropped that unit); SaleRuntime.permit_open (the HoldBridge check right before the SDK signer) looked only at B -> no
offer -> HOLD signer -> 'checkout_failed' (ABORTED_AFTER_CLAIM; buyer 이준영-a51d posted the failure publicly).
Fix: when is_open() adopts a newer activation it remembers the previous one for SWAP_GRACE_S (120 s). permit_open also
accepts an offer of that previous activation while the grace lasts, the offer's own not_after is ahead and the previous
activation is not revoked. Everything else is unchanged (gate, fresh inventory/cost checks, price rule, handoff).
Preimage == live sale_service e700952ea6e7adb1 (r51)."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
n = 'sale_service.py'
(HERE / 'preserved_r51').mkdir(exist_ok=True)
assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith('e700952ea6e7adb1'), n
shutil.copyfile(SALE / n, HERE / 'preserved_r51' / n)
shutil.copyfile(SALE / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""            with self._lock:                       # ROLLING: adopt the newer Parent-HMAC v2 activation
                self.activation = a = current
""", """            with self._lock:                       # ROLLING: adopt the newer Parent-HMAC v2 activation
                self._prev_activation, self._prev_until = a, self.clock() + SWAP_GRACE_S   # r52: in-flight checkouts
                self.activation = a = current
"""),
("""        now = self.clock()
        return any(permit.sku == v['sku'] and permit.unit == v['unit'] and self._permit_price_ok(permit.price, v)
                   and permit.grade == v['grade'] and permit.shop_url == v['shop_url'] and now < v['not_after']
                   for v in offers_of(self.activation))
""", """        now = self.clock()
        offers = list(offers_of(self.activation))
        prev = getattr(self, '_prev_activation', None)       # r52: renew swapped the activation mid-checkout
        if prev is not None and now < getattr(self, '_prev_until', 0):
            try:
                if not self._revoked(prev['activation_id']):
                    offers += list(offers_of(prev))
            except Exception:
                pass
        return any(permit.sku == v['sku'] and permit.unit == v['unit'] and self._permit_price_ok(permit.price, v)
                   and permit.grade == v['grade'] and permit.shop_url == v['shop_url'] and now < v['not_after']
                   for v in offers)
"""),
("""def offer_name(v):
""", """SWAP_GRACE_S = 120      # r52: an offer of the just-replaced activation stays signable this long (in-flight checkout)


def offer_name(v):
"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
