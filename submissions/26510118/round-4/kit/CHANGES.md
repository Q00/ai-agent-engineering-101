# Kit copy (Kiro Select, Round 4)

Copied on 2026-12-14 from upstream `scripts/round4` at 6741d85 (kit v5.3), as the 12/1 patch allows.

One change, marked with `[Kiro 2026-12-14]` in `agent_kit.py`:

- `Model.complete`: the socket timeout was a fixed 60 s, so a long answer from the market model (a forge of a
  2-4K-char tool) failed at 60 s even though the whole call may take 180 s. The socket now waits as long as the
  whole-call cap (`timeout`, 180 s).

`forge_runner.py`, the forge.json hash check, `market_kit.py`, `maroo.py`, `cli_model.py` and `miniapp.py` are
byte-for-byte the upstream files. Before this copy the shop ran on the class kit v5.2 (`scripts/round4`).
