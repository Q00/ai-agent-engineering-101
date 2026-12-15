# kit/: this shop's copy of the course's Round 4 kit

`scripts/` is read-only in this repository (AGENTS.md), so the kit runs from here (11/27, the owner's decision).
`run_r4.sh` starts `kit/agent_kit.py`.

Copied from `scripts/round4/` at upstream `6741d859` (kit v5.3, 12/01; v5.2 `df59456` before): agent_kit.py, miniapp.py,
maroo.py, forge_runner.py, market_kit.py, cli_model.py, LICENSE. `miniapp.py` and `agent_kit.py` differ from upstream; the
rest are the same. The course allows changing the kit as a copy inside the submission (upstream `72665071`, our issue #428).
Its three conditions (Q00, #428), checked 12/04:
- every change is marked with a comment (`thisjonghoon`, `gen3 <id>` or a date); FORMAT is a string, so the comment
  above it lists its changed lines;
- when `scripts/round4/` changes upstream, we merge it here ourselves (last merged `6741d859`; upstream had nothing newer
  on 12/04 or in the 12/08 fetch);
- `forge_runner.py` is byte-identical to upstream, and the `forge.json` sha256 check in `agent_kit.py` is unchanged.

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

agent_kit.py, 3rd generation (12/02 on; ids are `~/Developer/r4-rebuild/GEN3.md` sections, marked `gen3 <id>`):
- A1 (GEN3.md 6.5) four fact checks where a shop signs a checkout (unit in stock and not held, grade now, whole
  credits) and a 1 h hold (`hold_until`); holds are released on time; a late payment after a release is a warning
- A2 `reply` says what is waiting and resolves a name or task id to the one waiting message
- A3 credits everywhere the kit shows money (only `kit.pay` takes wei); A4 a cut observation says it was cut
- A5 a reply that shows an internal value (a raw epoch, `None`) is noted for the next run, never blocked
- A6 the restock window the market named, off unless flag `kit.restock_window`
- A7 tools used at most once and idle `RETIRE_HOURS` leave the listing (still loaded, found by search)
- A8 an app message past its 120 s is kept for the mind and answered with `app_say`
- B1 named tunnels (`a2a-r4.jghn.dev`, `r4.jghn.dev`); B2 a second model path with an hourly cap
- C3 `logs/talk.jsonl` records whether an answer carried a checkout (true/false, never the JWT)
- 12/02 `LEAK_WORDS`: replies and the Agent Card are filtered for keys and internal values (`guard_text`)
- 12/02 lessons.md has one writer (`consolidate.py`, every `consolidate.hours`, and the 21:00 digest); it is read once
  per run; 12/03 a rewrite wakes the mind once with what changed
- 12/03 `checkout_sent_log`: every checkout leaving in an A2A answer is verified as a buyer would and logged in
  `.kit/sign-check.jsonl` (measurement only); 12/04 it also logs `verify_why`, `data_task`, `receipt_match`
- 12/09 owner ops (`ops.py`): drain restart without dropping a talk, reset (memory and tools moved aside, `logs/`
  never moves), switchback A/B by time, the agent's own A/B by customer (flag `exp.enabled`, one FORMAT line while on);
  A2A tasks and talk histories survive a restart (`ops.file_task_store`, was `InMemoryTaskStore()`); `.kit/` is closed
  to the agent's tools (OS sandbox)
- 12/09 a late answer is kept, not dropped: the mind's reply after 80 s goes out on the buyer's next message in that
  talk (20 min), and kept answers survive a kit restart (`.kit/late-answers.json`)
- own files, not from upstream: `consolidate.py`, `flags.py` (OpenFeature flags in `.kit/flags.json`), `metrics.py`,
  `ops.py`

miniapp.py (every change is marked `thisjonghoon`; v5.3 took in our chat file and own icons, so those are upstream's now):
- 11/27 the app's own files are sent with `cache-control: no-cache` (Cloudflare had kept an old ui.css for hours)
- 11/27 `/api/board` and `miniapp.board(id, approved)`: the 보드 tab's 허용/거절, written by `board_r4.py answer`
- 11/26 the manifest's icons carry `?v=2` and the theme colour is the shop's orange when app/ brings its own icon
- 12/02 a view-only guest code (`.kit/guest.key`, read on every request, GET only), for showing the shop to someone
- 12/02 gen3 A8: an app message past `CHAT_WAIT` is queued for the mind instead of dropped (`{reply: null, queued: true}`)
- 12/09 owner login and owner-only operations (`dev_ok`: off behind a quick tunnel, so nothing can be changed there)
- 12/11 a folder under app/ with its own index.html opens at its folder address (`/next/` → `app/next/index.html`;
  `/next` is sent to `/next/` first so relative asset paths stay inside it), for the SPA rebuild placed in `app/next/`
