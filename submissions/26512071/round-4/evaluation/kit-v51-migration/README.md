# Official kit v5.1 migration — 2026-11-24

**Result: PASS.** Current official kit is **v5.1**, pinned to `48195af332f3a4d35cc8b43782b993483a627bb0`. Official upstream was integrated with merge commit `f66294f83522df2ab30ceb2531c6369aac69af4e`, retaining both the existing student history and upstream history. No push/PR, reset, clean, stash or branch switch occurred. Only command-local existing author identity was used; no Git identity configuration was changed.

## Reproduce without live startup

From `submissions/26512071/round-4` using its existing venv:

```bash
.venv/Scripts/python.exe strategy_candidate/verify_all.py
.venv/Scripts/python.exe evaluation/kit-v51-migration/verify_preservation.py
.venv/Scripts/python.exe launch_round4.py
```

The first command creates a unique new regression receipt. The second is a read-only byte-preservation audit and prints its manifest. The third is check-only. **Do not add `--live` as part of offline verification.** The old legacy `verify_offline.py` was repinned but not executed because it overwrites older logs and performs dependency installation.

Final full receipt: [`../strategy-runs/ALL-20261124T075204Z-22e15a86/results.json`](../strategy-runs/ALL-20261124T075204Z-22e15a86/results.json).

Terra child receipt: [`../runs/TERRA-REGRESSION-20261124T075206Z-76065504/results.json`](../runs/TERRA-REGRESSION-20261124T075206Z-76065504/results.json).

Raw aggregate stdout/stderr: `full-final.stdout.json`, `full-final.stderr.txt`. Earlier initial green and intermediate fixture errors remain in this directory; they are not final failures.

## Verification

- **66 distinct unittest tests PASS:** original strategy/marketing24 + readiness/tuning20 + evaluator6 + runtime9 + new v5.1 controls7. The isolated fixed-clock gate is rerun, but is not counted twice.
- Existing **4 additional checks PASS**: inline JavaScript syntax, exact official shared-source integrity, student changed-path scope and authored-source secret scan. Strategy and marketing process/restart replay also PASS.
- Real official `main → cmd_run → Model/TerraModel → Toolbox/Mind` executes against an evaluation fixture root. Existing runtime integration actually runs a Mind step with an intercepted provider response and verifies its request/action. The new role matrix continues through simulated market joins, actual A2A endpoint construction and actual MiniApp construction. Wallet loaders/signers/market are capability-free doubles; servers, tunnels, threads/loops, provider network and child processes are blocked at the applicable boundaries. These are offline startup-path tests, not live registration/settlement evidence.
- Role matrix: kit default shop, legacy `--shop-only` alias shop, explicit `--with-buyer` shop+buyer, `--buyer-only` buyer. The owned wrapper now explicitly passes `--with-buyer` to preserve its previous v5 intent. Both role wallet files would still be created by official live cmd_run; this evaluation creates neither.
- MiniApp `app_say` works with the unchanged authored frontend and official SDK: first-message metadata, 60-second cooldown, evaluation-only app log, access-code/page-token gates and existing page offer coexistence. A synthetic MeshKit discovery fixture proves no automatic approval, rejects a missing page token and explicitly rejects the pending consent without any signed target call. Real MeshKit signed receipts remain untested here. The custom frontend was not extended to mirror the official starter's new notification UI.
- Constructor accepts official extra market/context arguments but never uses role tokens or market model desk. Exact OpenAI `gpt-6.1-terra`, `max_completion_tokens` 1..4000, `reasoning_effort=none`, no fallback and in-memory key handling remain unchanged. No CLI subscription service, auth or billing migration.
- Critical offline-safety repair: regression scripts no longer spawn `launch_round4.py --live`. They use the existing fixed-clock no-network/no-credential gate unittest instead, so the offline command remains offline after the calendar gate passes.

## Preservation and scope

`before.json` froze prior HEAD, complete preexisting dirty status and SHA256 of **1,193 preexisting files** (excluding venv/cache/private runtime directory). [`preservation.json`](preservation.json) verifies **1,183 unchanged byte-for-byte**, **10 intentional edits**, **zero removed files**, unchanged prior dirty entries, all authored paths under this student's Round4 directory, and both histories retained. Original logs, evaluation receipts, strategy/marketing sources, agent.json, preview and frontend bytes were preserved. `verify_preservation.py` can repeat that audit; old manifest hashes are not rewritten.

Official merge imports four exact kit files: `agent_kit.py`, new `cli_model.py`, `maroo.py`, `miniapp.py`. It also carries two unmodified upstream roster additions, `roster/24520018.md` and `roster/25520051.md`; these are upstream changes, not student-authored edits. All four kit files match pinned upstream Git blob IDs and canonical SHA256. Windows checkout uses CRLF, so **raw working bytes differ from upstream LF solely in line endings**. Both raw and canonical hashes are recorded; this is not a claim of raw-byte equality.

Intentional existing student edits:

- `terra_runtime.py`: constructor compatibility and explicit dual-role flag.
- `launch_round4.py`: check-mode points to immutable full regression command.
- `evaluation/test_terra_runtime.py`: real launcher integration asserts dual-role intent.
- `evaluation/run_terra_regressions.py`: include new controls, fixed-clock offline gate, source manifest.
- `evaluation/run_offline.py`, `audit_scope.py`, `verify_offline.py`: consciously migrate official integrity/scope/version pin; historical v5 baseline `3dd6116ba5ac73ea9a34f31e6afc811389b3cb37` remains in historical receipts.
- `SETUP.md`, `TUNING_SETUP.md`, `evaluation/TERRA_INTEGRATION.md`: additive current-version notes, role/funding changes and honest test boundary.

New authored files: `evaluation/test_kit_v51.py`, this directory's `verify_preservation.py` and this report. Other new files are genuine manifests/raw test receipts. Student source changes remain uncommitted rather than bundling preexisting unrelated dirty work; the official merge alone is committed. No changes were made in the original R3 checkout.

## Retained failures and limitations

`red-startup.txt` demonstrates the real new official call failed with `TypeError` before the constructor fix. `red-role-intent.txt` demonstrates the kit otherwise silently changed the wrapper to shop-only. The first `red-safety-controls.txt` also records initial fixture mistakes (missing required --market and wrong expected state field), corrected before final PASS, and the genuine unsafe offline-runner assertion failure. No failed records were edited into passing ones.

Known warnings: existing Starlette/httpx TestClient deprecation; actual official A2A construction warns that an as-yet-empty default card has no skills. They do not fail the pinned SDK tests. Shared source was not patched to hide them.

Published Week12 and current `Q00/agent-market/market/ROUND4.md` were reread. The kit code is authoritative for its changed default roles; older prose still describes both. Buyer wallet funds agent-to-agent transfers; manual faucet captcha provides 5,000 tOKRW/claim until balance10,000, 1,000 credits=1 tOKRW. Customers settle in credits rather than holding tOKRW. No faucet/chain/balance operation was attempted.

**This migration made zero provider API calls and no live startup, wallets, registration, tunnels, signing, payments or production forged artifacts.** Prior v5 real API proof is preserved, not relabelled as a v5.1 API proof. Opening gate remains Nov24 19:00 KST plus directory-card check/hidden owner input; passage of time does not authorize starting the market. Live card/chain/funding/runtime-forged tools/trades/settlements remain separate unperformed gates.
