"""ROLLING_SALE round 38 (owner chat 2026-12-06 "진열 중인 상품 위주로 사게 해").
The card holds at most 20 SKUs (sale_service MAX_OFFERS; renew r36b keeps one slot per SKU). New SKUs bought while all 20
slots are taken cannot be listed (2026-12-06: G4649a646 x5 pushed out by G136b2537). PARENT_NEXT_WINDOW_RUN now reads the
live activation (SALE_SERVICE_ACTIVATION.json): when it already lists >= 20 distinct SKUs, the catalog given to the
Market AI is limited to SKUs we are listing (restock of what sells); with free slots the full catalog stays (new SKUs
allowed). If nothing listed is in the catalog, the window ends cleanly with no quote and no payment.
r34 exclusion, budget, MIN_OPEN_S/MIN_EXEC_S and every other rule unchanged. Preimage == live runner 31ca3d93b1e45205."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
n = 'PARENT_NEXT_WINDOW_RUN.py'
(HERE / 'preserved_r37').mkdir(exist_ok=True)
assert hashlib.sha256((D / n).read_bytes()).hexdigest().startswith('31ca3d93b1e45205'), n
shutil.copyfile(D / n, HERE / 'preserved_r37' / n)
shutil.copyfile(D / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""def catalog_rows(raw):
""", """LISTED_SLOTS=20  # r38 owner chat "진열 중인 상품 위주로 사게 해": card holds at most 20 SKUs
def listed_skus():
 try:
  a=json.loads((Path(__file__).resolve().parent/'SALE_NATIVE_OPUS_20261201'/'service_state'/'SALE_SERVICE_ACTIVATION.json').read_bytes())
  return {o['sku']for o in a.get('offers')or[]if isinstance(o,dict)and isinstance(o.get('sku'),str)}
 except(OSError,ValueError):return set()
def catalog_rows(raw):
"""),
(""" if not catalog:raise RuntimeError('catalog_empty_after_owner_exclusion')
""", """ if not catalog:raise RuntimeError('catalog_empty_after_owner_exclusion')
 listed=listed_skus()  # r38: slots full -> restock listed SKUs only
 if len(listed)>=LISTED_SLOTS:
  catalog=[x for x in catalog if x['sku']in listed]
  if not catalog:
   save({'state':'no_valid_market_decision_no_quote','reason':'r38_slots_full_no_listed_sku_in_catalog','window':window,'new_quotes':0,'new_payments':0});return
"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
