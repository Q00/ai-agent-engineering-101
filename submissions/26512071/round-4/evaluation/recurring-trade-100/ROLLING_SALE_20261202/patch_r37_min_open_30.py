"""ROLLING_SALE round 37 (owner chat 2026-12-06 "30초로 낮춰").
The hermes cron fires the buyer about every 2 min (dispatch ~58 s late each minute) while a restock window is open only
180 s, so with MIN_OPEN_S = 90 roughly one window in four was skipped (20:44 window: runs at 20:44:15 before open and
20:46:14 with 78 s left). MIN_OPEN_S 90 -> 30 in continuous_owner_buy.py and PARENT_NEXT_WINDOW_RUN.py. MIN_EXEC_S (15 s
re-check right before any quote/payment), budget, ledger, latch and every other rule unchanged.
Preimages == live: continuous_owner_buy f12864f80dcb2dfe, PARENT_NEXT_WINDOW_RUN 0763c528e0e026df."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
(HERE / 'preserved_r36').mkdir(exist_ok=True)
for n, pre in (('continuous_owner_buy.py', 'f12864f80dcb2dfe'), ('PARENT_NEXT_WINDOW_RUN.py', '0763c528e0e026df')):
    assert hashlib.sha256((D / n).read_bytes()).hexdigest().startswith(pre), n
    shutil.copyfile(D / n, HERE / 'preserved_r36' / n)
    shutil.copyfile(D / n, HERE / 'staged' / n)

patch(HERE / 'staged' / 'continuous_owner_buy.py', [
    ("MIN_OPEN_S = 90\n", "MIN_OPEN_S = 30                       # r37 owner chat \"30초로 낮춰\" (was 90)\n"),
    (">=90 s left", ">=30 s left (r37)"),
])
patch(HERE / 'staged' / 'PARENT_NEXT_WINDOW_RUN.py', [
    ("MIN_OPEN_S,MIN_EXEC_S=90,15\n", "MIN_OPEN_S,MIN_EXEC_S=30,15  # r37 owner chat \"30초로 낮춰\" (was 90,15)\n"),
])
for n in ('continuous_owner_buy.py', 'PARENT_NEXT_WINDOW_RUN.py'):
    print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
