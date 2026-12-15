# Continuous owner buy — parent activation instructions (NOT activated)

Status: source + offline tests only. No cron registered, no accepted approval written, no live `--run` executed.

## What it is
`continuous_owner_buy.py --run` is one finite foreground attempt, scheduled every minute. It reuses the unmodified
`PARENT_NEXT_WINDOW_RUN.py` (prepare -> official Market model decide -> sealed capture -> execute approval ->
`cmd_execute`) inside a bounded child process with a fresh copy of the runner module whose WORK/OUT/CLAIM/CONTROL point
to `CONTINUOUS_BUY_STATE/windows/r4_<closes_at>/`. ROOT, the original lifetime100 DB, snapshot, templates and the owner
hold amendment stay fixed. Root `PARENT_NEXT_WINDOW_CONTROL.json` / `PARENT_NEXT_WINDOW_CLAIM.json` are never touched.
SKU, quantity and expected resale come only from the market model; no wrapper quantity/SKU ceilings.

## Exact scheduler job (see CONTINUOUS_BUY_CRON_JOB.json; exactly one job)
- interpreter: `C:\Users\qkrgk\Projects\agent-course-round4\submissions\26512071\round-4\.venv\Scripts\python.exe`
- argv: `[<interpreter>, "CONTINUOUS_BUY_LAUNCH.py"]` (launcher runs the consumer `--run` once)
- workdir: `...\recurring-trade-100\OWNER_BATCH_1575881874717548565`
- schedule: `* * * * *`, `no_agent: true`, scheduler allowance 540 s. Launcher caps consumer at 480 s plus <=30 s owned-tree cleanup; inner runner child timeout 450 s (model 170 + native 240 + 40 overhead).

## Parent acceptance (parent only)
1. Re-run `python continuous_owner_buy.py --check` and the three suites below; confirm pins.
2. Copy `CONTINUOUS_BUY_APPROVAL_TEMPLATE.false.json` to `CONTINUOUS_BUY_APPROVAL.json` and set `accepted: true`
   only after independent review. Every pin must match at each tick: ongoing message 1576978634256818258, previous
   hold owner 1575912758547845241, continuous + runner script sha256, current source manifest, standalone SDK
   `market_kit.py` sha256, original DB path, init id, lifetime cap (unchanged), gas reserve 100, state dir,
   schedule, `budget_increase: false`. Any source edit => re-approval.
3. Register the single job. Do not run the one-shot root runner concurrently.

## Fail-closed controls (per tick, in order)
| condition | effect | stdout |
|---|---|---|
| `/api/restock` round != 4 | stop, no further calls | BLOCKED |
| closed | nothing written, no model/quote/pay (even with missing approval) | empty |
| live lock holder (PID+birth) | exit 0, zero activity | empty |
| dead/unreadable lock holder | never stolen; parent removes after reconcile | BLOCKED |
| `CONTINUOUS_BUY_STATE/LATCH.json` exists | no execution until parent reconciles and removes it | BLOCKED |
| approval missing/false/any pin mismatch | zero activity | BLOCKED |
| < 90 s left | zero activity | empty |
| DB unresolved != 0 | latch | BLOCKED |
| remaining <= 100*CREDIT_WEI | stop | BLOCKED |
| window already claimed (O_EXCL, kept even on HOLD/failure) | zero activity | empty |
| model declines / invalid qty / 429 supply_closed with zero new paid | no retry this window | empty |
| ok with DB-confirmed new paid units == new hold receipts | receipt (new + total, DB readback) | PAID_HOLD_RECEIPT |
| timeout (tree killed), exception, UNKNOWN, ok without matching DB receipts | latch | BLOCKED latched |

## Offline evidence commands (run from workdir with the venv interpreter)
- `python -m unittest -v test_continuous_owner_buy` -> CONTINUOUS_BUY_TESTS_continuous.txt
- `python -m unittest -v test_parent_next_window` -> CONTINUOUS_BUY_TESTS_parent_next_window.txt
- `PYTHONPATH=<HERE>;<round-4>;<recurring-trade-100>;<SCOPE_EXPANSION_1575830041672032368>;<scripts/round4>`
  `TMPDIR/TEMP/TMP=<HERE>/CONTINUOUS_BUY_fixture_tmp python -m unittest -v test_hold_run_approved_sdk`
  -> CONTINUOUS_BUY_TESTS_hold_run_approved_sdk.txt (offline SDK financial 2-unit fixture, not live)

Test tiers: GENUINE = unmodified runner code exercised with fake market HTTP + fake prepare/decide/execute RPC and a
fixture DB; paid counts in the two-window test are simulated on top of real fixture readback. SYNTHETIC = sleeping
child for the timeout/tree-kill path. Neither proves a live payment.

## Known blockers / notes
- Authorship: initial implementation and 20 tests are actual claude-opus-5-5. Hermes independently added exact-window/round rechecks, standalone SDK recheck at execute, live-parent child binding, bounded quiet launcher and seven acceptance tests after the one-turn correction generation hit CLI billing cap before executing. No claim of Claude execution of those corrections.
- CLI accounting warning: the second invocation hit `error_max_budget_usd` before its tool ran. Combined actual spend and turn counts are recorded in CONTINUOUS_BUY_INDEPENDENT_VERIFY.json; the CLI's per-response billing cap can overshoot.
- Current acceptance is the independent final suite, not the earlier CONTINUOUS_BUY_TESTS_continuous.txt 20-test source revision. Inspect CONTINUOUS_BUY_INDEPENDENT_TESTS.txt and CONTINUOUS_BUY_INDEPENDENT_VERIFY.json.
- Parent acceptance and cron registration are outstanding (by design).
- The lock is `CONTINUOUS_BUY_STATE/GLOBAL.lock`; it is not the parent's supervisor transition lock. The parent must
  not run the one-shot runner or other financial executors while the job is registered, or unify the lock.
- Sale side is out of scope here; HOLD units stay ready=false until a separately verified sale restoration.
