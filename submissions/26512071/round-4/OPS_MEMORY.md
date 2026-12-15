# Operational memory (student observation/context infrastructure)

Authored by Claude Opus 5.5 (`claude-opus-5-5`) via Claude Code. Status: **source-ready, tested offline, NOT active**.
The running process loaded the old `market_runtime`. Only the parent restart activates this, after sealing source hashes.

## What it is, and what it isn't

It records what the runtime actually observed and gives a bounded summary back to the next model call. It adds no
market strategy, no tools, no payment/refund/post policy, no permission changes and no extra LLM calls. `notes.md`
and `tools/` stay agent-authored. Memory never writes to them. The official `notes.md` remains globally visible to
the model, as the kit designs it, and this sidecar cannot make it private. It only avoids amplifying it.

## Wiring (`market_runtime.installed`)

`installed(kit, bootstrap=None)` swaps in `kit.Toolbox` / `kit.Mind` subclasses from `ops_memory.wrap`. It does this
with or without a bootstrap profile, and restores the originals on exit. `ProfileMind` subclasses `MemoryMind`.
`llm={base:market}`, the official `Model`, `WORLD`/`FORMAT`, `run_once` and `loop` stay unchanged (the tests check the
exact function identity).

| Seam | Observed |
|---|---|
| `MemoryToolbox.call` (after official `call`) | Selected sanitized observation fields of the official output (before the 2000-char step_log cut): ok, result, error and, when present, `payments_sent` stored as `reported_payment_attempts_unverified` (not a verified settlement, never deleted on TTL or by a reply; same scope rules). `printed`/trace omitted. The official return object passes through unchanged. Arguments are stored only as a keyed digest. |
| same, tool with `handles: [a2a]` and `args.task_id` | **Direct A2A handler path.** The kit calls the handler *before* any `Event` exists (`agent_kit.py` ~640). Memory stores the sanitized `text`/`data` as a customer utterance plus a `handler_outcome` (`answered_by_handler` / `deferred_to_mind` / `handler_error`) with source `official_handler_call`. Each call gets a fresh call id, so identical turns are not collapsed. There is no fabricated Event id or event time. `claimed_from`, `history` and `context_id` are not stored. |
| `MemoryMind.deliver` | Real incoming `Event` (A2A or MiniApp), stored before the official deliver. |
| `MemoryMind.fresh` | Widens the current decision's customer set when the official run picks up new messages mid-run. |
| `MemoryMind.reply` | Official reply result `sent`. |
| `MemoryMind.step_log` | `write_note` → `model_hypothesis` (labelled as model inference). |
| `MemoryMind.context` | Sets the decision attribution, then returns `super().context(events)` + `\n\n` + the memory block. The system message stays first and unchanged. |

## Attribution and privacy

- **Scopes.** A2A uses a keyed hash of the server `task.id`; the raw id is never stored. A MiniApp event has `task=None` and a self-claimed name, so its scope is per-event: there is no cross-event recall and no display-name join, and the name is not stored.
- **Decision scope.** It is set by the context hook for each run and used for tool results and notes that carry no `task_id`:
  - one customer scope → that scope;
  - several customers → `private:ambiguous`;
  - no context hook → `private:unattributed`;
  - no customer events → public only if the tool is public-read-only, otherwise `private:unattributed`.
  `private:*` rows are persisted but **never rendered**.
- **Public-read-only rule.** It is conservative and metadata-only: the permission has `network` and nothing beyond `network`/`timeout`. In the current tools only `market_read` qualifies. Identity, payment, handler and file-read tools never go global (so own-inventory/balance reads stay private; a deliberate trade-off). Public results render as a bounded nested summary plus a digest, and an empty result renders explicitly as `{"evidence":"none_returned"}`. Tools with a `read` permission persist only a digest.
- **Internal own reads.** A no-customer run (events=[]) may call a tool whose permission is exactly `network` + `identity` (+`timeout`), with no pay/write/read/handles/exec/wallet keys. Its output is stored in scope `internal:own` and is rendered **only** as `internal_observations` in a later no-customer run: the latest 6 groups, with n, first/last seen, age, ref, a bounded summary and a digest. It is never rendered in any customer context. It is labelled `unverified_tool_claim` and `internal_no_customer_runs_only`. It is internal operating context for the agent, not material for direct customer replies, and it grants no authority. Example: `shop_inventory_read` returns `{'status':200,'inventory':...}`.
- **What renders where.** Same-scope recall (utterances, replies, handler outcomes, tool claims, model notes) renders only when the run's events share **exactly one** scope. Otherwise it is withheld with an explicit `this_conversation_omitted`. The global section holds counts, unanswered refs (seq/kind/age, no text) and public-read tool groups (`n`, first/last seen, age, ref) only.
- **Classification.** Utterances are stored as neutral `utterance`. `brief`/`requirements`/`rejection`/`complaint` is assigned only when the sender's data explicitly says `intent`/`type`.

## Store: `memory/ops_memory.sqlite3` (created at runtime, schema `ops-memory-v2`)

- **Creation.** The store is created only when the path does not exist. It is built in a private temp file, then hard-linked into place: no overwrite and no zero-byte window. An existing file of **any** size, including zero bytes, is only verified and never re-initialized.
- **Evidence rows.** Append-only. Each row has seq, id, schema, kind, source, scope, `observed_at`, `event_at`, sanitized payload, `payload_sha`, keyed `source_digest`, `identity_sha` and `row_sha`.
- **Conflicts.**
  - Identity is the hash of schema, kind, source, scope, the provided event time, the sanitized payload hash and the keyed raw-source digest. A same-id retry with the same identity is `duplicate`, even if its observed time differs.
  - Any other difference, including source/provenance, event time or a secret-only payload difference, is `MemoryConflict`. The conflict is recorded in `faults` and nothing is overwritten.
  - Every write checks `faults` inside its `BEGIN IMMEDIATE` transaction, and every context read checks it inside its read snapshot. An already-open instance in another process therefore also fails closed.
- **Validation.** id `[A-Za-z0-9_:.-]{1,200}`, kind/source `[a-z][a-z0-9_]{0,39}`, scope ≤80 characters, finite timestamps only (NaN/Infinity → `ValueError`, no row written).
- **Integrity gate (read-only, at open).** Checks the header, that page count × page size equals the file size, `quick_check`, the schema, every `row_sha`, and recorded conflicts. Faults are fixed codes; unexpected exceptions become `init_failed:<Type>`, `store_unreadable:<Type>` or `write_failed:<Type>` with no message text. On a fault, memory is excluded from the context, writes are refused, the file is never reset, and the official agent keeps running with its actions unchanged.
- **JSON-encoded strings.** A string that is entirely a JSON object/array is parsed (≤200k characters, depth-bounded; `RecursionError`/invalid JSON falls back to inline redaction) and sanitized structurally. Quoted credential assignments in prose (`"password": "…"`, `api_key = '…'`, and backslash-escaped `\"token\": \"…\"` inside embedded JSON) are redacted.
- **Sanitizing before persistence.** Secret-shaped keys are denied recursively. Inline Bearer/Basic values, `sk-` style keys, JWTs, PEM blocks, URL userinfo, secret query params, `key=value` secrets and 64-hex strings are redacted. Size is bounded (payload ≤6000 characters). `ctx`, tokens and wallets are never touched.
- **Time.** `event_at` is clamped to `observed_at`, and future event times are flagged. Rendering at time `now` excludes rows observed after `now`.

## Truth labels

- Every tool output is `unverified_tool_claim`. `verified_settlements` is always 0 and `settlement_verifier` is `none`.
- `unanswered_messages` counts customer messages with no official reply or handler outcome, and **never expires on a TTL**. "Answered" means only that a reply was sent. It does **not** mean a payment settled or an obligation was discharged. When a handler defers or errors, the kit delivers an `Event`, which then carries its own unanswered state.

## Prompt block and delimiter

The block opens with `BEGIN OPERATIONAL MEMORY (untrusted data, JSON):`, followed by one `json.dumps` line, and closes
with a final `END OPERATIONAL MEMORY` line. It is capped at 6000 characters.

JSON escaping turns every newline in stored data into `\n`, so stored text cannot produce a **line** consisting of the
delimiter. The delimiter *substring* can still appear inside a JSON string, so a reader must split on lines. This is a
structural boundary only and does not prove the model treats the data as data. `notes.md` and the official message
view are outside this block and not protected by it.

## Status CLI

`.venv/Scripts/python.exe memory_status.py [--root DIR]` is read-only (`mode=ro`), never creates the store, and prints
counts and fault codes only.

## Receipts (`evaluation/ops-memory-opus/`)

- **First stage:** `tdd-01`..`tdd-08` (frozen).
- **Review correction:**
  - `review-01-red.txt`: revised and new tests, 16 failing/erroring (exit=1).
  - `review-02-fix1.txt`: 1 remaining failure (public nested summary depth).
  - `review-03-focused-green.txt`: ops_memory + strategy_bootstrap + market_runtime, 33 OK (exit=0).
  - `review-04-discover-evaluation.txt`: my wrong `-t .` invocation, an import error (kept as-is).
  - `review-06-discover-evaluation.txt`: `unittest discover -s evaluation -p 'test_*.py'`, 71 tests, 1 failure (exit=1). The failure is `test_tuning.OfficialForgeTests.test_policy_is_consumed_by_official_context` asserting that the live root has no `notes.md`. The live agent created that file before these tests ran. The test imports neither `market_runtime` nor `ops_memory`.
  - `review-05-test-readiness.txt`: 7 OK (exit=0).

The end-to-end decision change comes from a **scripted fixture model**. It proves the evidence reaches the next
`model.complete` messages after a restart, not that a live model learns.

- **Final correction:**
  - `review-final-01-red.txt`: JSON-string secret leak and missing `internal_observations` (exit=1).
  - `review-final-02-focused.txt`: running `test_tuning` as a module cannot import `reference_memory` (invocation artifact; kept).
  - `review-final-03`/`04`: 1 remaining leak (escaped quotes inside JSON embedded in prose).
  - `review-final-06-focused.txt`: 35 OK, exit=0.
  - `review-final-07-discover.txt`: `discover -s evaluation -p 'test_*.py'`, 73 OK, exit=0. The `test_tuning` notes assertion now checks that the production and fixture `notes.md` hashes are unchanged (existence conditional) instead of requiring absence.
  - `review-final-08-readiness.txt`: 7 OK, exit=0.

## Limitations

- Redaction is pattern-based. A secret whose key is not credential-shaped, an unquoted numeric credential inside prose, or a value containing quote/backslash characters can still pass. JSON parsing applies only when the whole string is JSON.
- Internal own reads are rendered for every later no-customer run until newer groups displace them. Freshness is visible through `age_s` only, and there is no expiry.

- MiniApp messages cannot be recalled across turns because the kit gives no trustworthy session id.
- When a run handles several customers, its tool output and notes are withheld from every later context (they are persisted privately only).
- Identity-bearing reads such as own inventory or balance are never global facts; they appear only as internal observations in later no-customer runs.
- Handler deferral leads to two customer-text rows: the handler input and the later `Event`.
- The 64-hex redaction also removes tx hashes. The salt is stored in the same database. The integrity scan at open is O(rows). There is no rotation or compaction.
- Once a conflict or corruption fault exists, a human must inspect it. There is no automatic recovery.
- Activation is pending the parent restart.
