# WINDOWS_CLAUDE_READY_20261130

Machine-readable version: `WINDOWS_CLAUDE_READY_20261130.json`.

## Verdict
**NO SOURCE CHANGE NEEDED.** Readiness: **READY_PENDING_PARENT_PIN_ACCEPTANCE**.

Only one blocker remains, and only the parent can clear it. `PARENT_NEXT_WINDOW_CONTROL.json` has a stale `script_sha256`. `pin_problems()` returns exactly `['script_sha_stale']`.

## Proposed control change (parent only, author did NOT apply)
| field | from | to |
|---|---|---|
| `script_sha256` | `21f9a0188a9d4be0a8af77bfc24b8b57990d88d5625b8259170449d29216f043` | `614655c8e7e6b0f29c1ec840c685636383fbbd9bd1581e781bedae866fde337f` |

Every other field stays as it is: `accepted`, `owner_message_id 1575912758547845241`, `source_manifest_sha256 69f168a8…3a14`, `scope`, `baseline_hold_receipt_id 0`, `original_liability_wei 17088820000000000000`.

## Verification (exact)
- `.venv/Scripts/python.exe BATCH/PARENT_NEXT_WINDOW_RUN.py --check` exited 0 with `unresolved 0`, `remaining_wei 82911180000000000000`, `public_closed true`, and manifest `69f168a8…3a14`.
- `BATCH/HOLD_EXECUTION_run_tests.py READY_20261130_FULL194` covered 8 modules. Result: **Ran 194, OK, exit 0**.
- `BATCH/HOLD_EXECUTION_run_tests.py READY_20261130_WINDOW13 test_parent_next_window` result: **Ran 13, OK, exit 0**.
- The live DB and the control, owner amendment, template and DECISION_EXECUTE_APPROVAL files had the same sha256 before and after the tests. No claim file was created and no `MAIN_NEXT_WINDOW_RESULT.json` was written.

## Actor runtime evidence (not a proof of loaded source)
- The actor is PID 52492, born at 1795801851.837649. It was spawned through the `.venv` redirector PID 62512, with entry point `PARENT_HOLD_LAUNCH.py`.
- Every source the actor imports has an mtime earlier than the actor's birth: the transport, capture, cli, native, owner_batch, hold_maintenance, pacing, bootstrap and SDK files.
- `PARENT_NEXT_WINDOW_RUN.py` is the only file modified after the actor's birth. The actor does not import it; it is the parent-side CLI.
- **Limit:** this is mtime evidence only. The disk manifest pin does not prove which source the actor loaded. The actor's `status` route needs the app key, so I did not call it. It also recomputes the manifest from disk, so it could not prove loaded source either.

## Owner authority files (verified present; not authority by themselves)
- `PARENT_HOLD_OWNER_AMENDMENT.json` (sha `560cfca5…a440`): owner id 1575912758547845241, `hold_pending_registration`, `execution_accepted false`.
- `PARENT_USER_AMENDMENT.json` (sha `cfdec19b…d54b`): owner id 1575881874717548565, quantity exception for this finite batch only, `production_execution_accepted false`.
- I could not verify the underlying owner messages. Execution authority comes from the parent accepting the control pin, not from these files.

## Parent commands (PowerShell)
```powershell
cd C:\Users\qkrgk\Projects\agent-course-round4\submissions\26512071\round-4
$env:PATH = "$PWD\.venv\Scripts;$env:PATH"
$B = "evaluation\recurring-trade-100\OWNER_BATCH_1575881874717548565"
# 1) parent: apply the single script_sha256 change above, then:
(Get-FileHash "$B\PARENT_NEXT_WINDOW_RUN.py" -Algorithm SHA256).Hash.ToLower()   # 614655c8...337f
.\.venv\Scripts\python.exe -c "import sys,json;sys.path.insert(0,r'$B');import PARENT_NEXT_WINDOW_RUN as R;print(R.pin_problems(json.loads(R.CONTROL.read_bytes())))"   # []
.\.venv\Scripts\python.exe "$B\PARENT_NEXT_WINDOW_RUN.py" --check
Invoke-RestMethod https://market.ourolabs.ai/api/restock   # wait for open:true
# 2) ONCE, between opens_at and closes_at-90s (current window 22:03:26 to 22:04:56 KST; closes 22:06:26):
.\.venv\Scripts\python.exe "$B\PARENT_NEXT_WINDOW_RUN.py" --run 2>&1 | Tee-Object "$B\MAIN_NEXT_WINDOW_RUN.log"
Get-Content "$B\MAIN_NEXT_WINDOW_RESULT.json"
# 3) No automatic retry. The claim file makes each accepted control one-shot.
```

## Expected outcomes
- **Normal zero-quote deferrals:**
  - `deferred_closed_window_no_quote`
  - `deferred_insufficient_window_time_no_quote`
  - `window_ended_before_execution_no_quote`: the market AI decision can take up to 170 s of the 180 s window, and execution needs at least 15 s left.
  - `no_valid_market_decision_no_quote` and `model_quantity_invalid_no_quote`
  - `deferred_supply_closed_429_no_retry`: the same normal rejection as `MAIN_FIRST_LIVE_HOLD_EXECUTE.log`. It does not permit a bypass.
- **Stop states:** `UNKNOWN_allstop*` (stop everything), `halted_no_automatic_retry`, `pin_mismatch_*`.
- **Success:** `execution_returned_verify_receipts`. The parent then verifies `held_receipt_readback` and `ledger_after`. Held units stay out of public view.

## Author did not
Run `--run`; use quote, pay, JWT or the app key; restart or kill the actor; edit the control or approvals; write to the DB or the public site; touch the claim or nonce; or output secrets.
