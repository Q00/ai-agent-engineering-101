# kit/: this shop's copy of the course's Round 4 kit

`scripts/` is read-only in this repository (AGENTS.md), so the kit runs from here (11/27, the owner's decision).
`run_r4.sh` starts `kit/agent_kit.py`.

Copied from `scripts/round4/` at upstream `6741d859` (kit v5.3, 12/01; v5.2 `df59456` before): agent_kit.py, miniapp.py,
maroo.py, forge_runner.py, market_kit.py, cli_model.py, LICENSE. `miniapp.py` and `agent_kit.py` differ from upstream; the
rest are the same. The course allows changing the kit as a copy inside the submission (upstream `72665071`, our issue #428).

**Keep `WORLD` in agent_kit.py identical to upstream.** The market's model desk serves a call only when the first system
message starts with the kit's `WORLD` (`market/llm_gateway.py`, `not_the_kit` otherwise). FORMAT and the context may change.

agent_kit.py (owner's decisions, each with a fresh reading):
- 11/30 `2184ba4`, `df2cd64`, `72d274a` token budget: the last 3 steps whole, older moves/observations cut to 400/500
  characters, messages that arrive mid-run kept whole, tools idle 6 h by name only, the time line last, `read_tool docs`
  (FORMAT gained that one line)
- 11/30 `4477a8b` model-call socket timeout 60 → 170 s (forge output of ~8k characters was cut at 60 s)
- 12/01 notes summary: `write_note` with `summary: true` replaces `notes-summary.md` (2,500 characters), which every run
  sees whole before the last 500 characters of `notes.md`; without a summary the last 3,000 as before. Tools used at
  most once and forged over an hour ago show by name only.
- 12/01 notes past 20,000 characters: the kit moves the oldest part word for word to `notes-archive.md` (the last
  3,000 stay); a missing or 6 h old summary adds a one-line reminder. `AGENT_CALLS_PER_HOUR` caps model calls (0 = no
  cap, the default). Each call's size and time go to `.kit/calls.jsonl` (no content).
- 12/01 the tool list shows only the tools in use (handlers, forged within the hour, used twice or more in the last 6 h);
  the rest (about 240 one-offs) are kept and callable but listed as one line. `read_tool` name `tools:<words>` finds them
  by name or description, most used first. No tool file is moved or deleted.
- 12/01 `.kit/notice.md`, if present, is shown once in the next run's context (a fresh start from the owner's setup) and
  renamed `notice.shown-<ts>.md`.

miniapp.py (every change is marked `thisjonghoon`; v5.3 took in our chat file and own icons, so those are upstream's now):
- 11/27 the app's own files are sent with `cache-control: no-cache` (Cloudflare had kept an old ui.css for hours)
- 11/27 `/api/board` and `miniapp.board(id, approved)`: the 보드 tab's 허용/거절, written by `board_r4.py answer`
- 11/26 the manifest's icons carry `?v=2` and the theme colour is the shop's orange when app/ brings its own icon
