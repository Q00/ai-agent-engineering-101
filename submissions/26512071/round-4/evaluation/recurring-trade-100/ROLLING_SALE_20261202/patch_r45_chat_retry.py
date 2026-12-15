"""ROLLING_SALE round 45 (owner chat "고쳐", 2026-12-08 14:2x). Customer chat replies failed with OSError when the market
model desk connection dropped (5 times on 12-08: 05:51, 12:20, 12:21x2, 13:22, 14:05); the customer got no reply.
Change: sale_service converse retries model.complete on OSError, at most 2 more times, only while the failed call took
< 20 s (a 60 s timeout is not retried, so the A2A reply is never held for minutes). Preimage sale_service 77500730876cbb67."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
n = 'sale_service.py'
(HERE / 'preserved_r44').mkdir(exist_ok=True)
assert hashlib.sha256((SALE / n).read_bytes()).hexdigest().startswith('77500730876cbb67'), n
shutil.copyfile(SALE / n, HERE / 'preserved_r44' / n)
shutil.copyfile(SALE / n, HERE / 'staged' / n)
patch(HERE / 'staged' / n, [
("""            for attempt in (1, 2):                  # r35: one retry when the first answer is not a valid reply move
""", """            def _mc(*a, **k):                       # r45: retry fast transient model-desk connection errors (OSError)
                for _i in range(3):
                    _t0 = time.time()
                    try:
                        return model.complete(*a, **k)
                    except OSError:
                        if _i == 2 or time.time() - _t0 >= 20:
                            raise
                        rec['os_retries'] = _i + 1
                        time.sleep(1.5 * (_i + 1))
            for attempt in (1, 2):                  # r35: one retry when the first answer is not a valid reply move
"""),
("""                raw = model.complete([""", """                raw = _mc(["""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
