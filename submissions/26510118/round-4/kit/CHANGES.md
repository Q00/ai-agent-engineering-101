# Kit copy (Kiro Select, Round 4)

Copied on 2026-12-14 from upstream `scripts/round4` at 6741d85 (kit v5.3), as the 12/1 patch allows.

Two changes, each marked with `[Kiro 2026-12-14]` in `agent_kit.py`:

- `Model.complete`: the socket timeout was a fixed 60 s, so a long answer from the market model (a forge of a
  2-4K-char tool) failed at 60 s even though the whole call may take 180 s. The socket now waits as long as the
  whole-call cap (`timeout`, 180 s).
- `run`, the mini app's tunnel (added 12/14 ~17:00, commit 5bca341): a slow trycloudflare raised an error after the
  shop had joined, and the crash took the shop down with the page (16:55-16:59, three restarts). The page's tunnel
  now opens in a background thread and is retried every 60 s, up to 60 times; the access code stays on.

The comment on `KIT_VERSION` still says "one change"; it was written before the second change and is left as it ran.

`forge_runner.py`, the forge.json hash check, `market_kit.py`, `maroo.py`, `cli_model.py` and `miniapp.py` are
byte-for-byte the upstream files (checked against upstream 6741d85 on 12/15). Before this copy the shop ran on the
class kit v5.2 (`scripts/round4`).
