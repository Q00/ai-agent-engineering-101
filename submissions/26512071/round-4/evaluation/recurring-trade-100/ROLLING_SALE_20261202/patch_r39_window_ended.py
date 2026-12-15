"""ROLLING_SALE round 39 (repair of r37 "30초로 낮춰"; 2026-12-07 09:23 latch window r4_1796602998).
With MIN_OPEN_S 30 a window can close while the Market AI decision is still running (window claimed with 56 s left).
The runner's next window_state() then sees the NEXT window (different closes_at) and continuous_owner_buy.bound_window
raised claimed_window_or_round_changed_no_retry -> halted -> latch, although no quote/payment had started (both runner
window checks, run() lines ~102 and ~161, precede every quote). bound_window now returns the claimed window as CLOSED
when the round is unchanged and the claimed window's closes_at has passed, so the runner records its own clean
'window_ended_before_execution_no_quote' (CLEAN_NO_QUOTE). A round change or any other mismatch still raises.
Preimage == live continuous_owner_buy b4367f5feda7e535."""
import hashlib, shutil
from pathlib import Path
from patchlib import patch

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
n = 'continuous_owner_buy.py'
(HERE / 'preserved_r38').mkdir(exist_ok=True)
assert hashlib.sha256((D / n).read_bytes()).hexdigest().startswith('b4367f5feda7e535'), n
shutil.copyfile(D / n, HERE / 'preserved_r38' / n)
shutil.copyfile(D / n, HERE / 'staged' / n)

patch(HERE / 'staged' / n, [
("""    def bound_window():
        w = original_window()
        if w.get('round') != ROUND or f"r4_{int(w['closes_at'])}" != wid:
            raise RuntimeError('claimed_window_or_round_changed_no_retry')
        return w
""", """    def bound_window():
        w = original_window()
        claimed_close = int(wid.split('_', 1)[1])
        if (w.get('round') == ROUND and f"r4_{int(w['closes_at'])}" != wid
                and isinstance(w.get('now'), (int, float)) and w['now'] >= claimed_close):
            return dict(w, open=False, closes_at=claimed_close)   # r39: claimed window ended -> clean no-quote
        if w.get('round') != ROUND or f"r4_{int(w['closes_at'])}" != wid:
            raise RuntimeError('claimed_window_or_round_changed_no_retry')
        return w
"""),
])
print('staged', n, hashlib.sha256((HERE / 'staged' / n).read_bytes()).hexdigest()[:16])
