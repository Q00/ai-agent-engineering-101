"""ROLLING_SALE round 44 (fix of r43, 2026-12-07 18:5x). r43 set held goods_credits = max(inventory cost, paid unit price),
but sale_service.handle still refused when fresh inventory cost != goods_credits ('held_goods_cost_drift'): customer
김동규-4e03 was refused on 둥굴레차. New check: inventory cost <= goods_credits <= acquisition_credits (goods basis is the
paid unit price, never below the fresh market cost, never above the paid lot). Preimage sale_service 88a920d8f6ca4539."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
n = 'sale_service.py'
(HERE / 'preserved_r43').mkdir(exist_ok=True)
assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith('88a920d8f6ca4539'), n
shutil.copyfile(SALE / n, HERE / 'preserved_r43' / n)
shutil.copyfile(SALE / n, HERE / 'staged' / n)
patch(HERE / 'staged' / n, [
("""            if mine[0].get('cost') != act['price_source'].get('goods_credits'):
                raise sn.Refuse('held_goods_cost_drift')                 # fresh inventory goods cost == listed basis
""", """            _c, _g, _a = mine[0].get('cost'), act['price_source'].get('goods_credits'), act['price_source'].get('acquisition_credits')
            if not (type(_c) is int and type(_g) is int and type(_a) is int and 0 < _c <= _g <= _a):
                raise sn.Refuse('held_goods_cost_drift')                 # r44: fresh cost <= paid-unit basis <= paid lot
"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
