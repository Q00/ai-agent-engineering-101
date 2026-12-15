"""ROLLING_SALE round 41 (owner chat 2026-12-07 "좀더 적극적으로 사라"). Since r38 the Market AI's catalog was narrowed to
the 20 listed SKUs (then r40 cut it to ~10), so its forum-demand searches (e.g. 순살치킨, 세탁세제) matched nothing:
r4_1796634199 had 12 queries, 12 rejected, 0 candidates. r41 drops the r38 listed-only narrowing: the full buyable
market catalog (minus r34 exclusions) goes to the Market AI again. r40 stays: SKUs with > 2 units in stock and listed
SKUs whose last paid unit cost >= listed price are still removed. Budget, quote gate, MIN_OPEN_S unchanged.
Preimage == live runner 91706ab4a51bc915."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
n = 'PARENT_NEXT_WINDOW_RUN.py'
(HERE / 'preserved_r40').mkdir(exist_ok=True)
assert hashlib.sha256((D / n).read_bytes()).hexdigest().startswith('91706ab4a51bc915'), n
shutil.copyfile(D / n, HERE / 'preserved_r40' / n)
shutil.copyfile(D / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
(""" listed=listed_skus()  # r38: slots full -> restock listed SKUs only
 if len(listed)>=LISTED_SLOTS:
""", """ listed=listed_skus()  # r38 listed-only narrowing disabled by r41 (owner "좀더 적극적으로 사라"); r40 caps still apply
 if False and len(listed)>=LISTED_SLOTS:
"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
