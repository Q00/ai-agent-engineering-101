## 최종 인수 보정 (Hermes 독립검증; 아래 초기 저자 메모보다 우선)

최종 source 기준 독립 실행: phase ROOT 9/9, candidate 9/9, isolated fullapply 2/2, postforge release 7/7, reload 20/20 모두 exit0. 보호89 drift0, production run pin 없음. 근거: `../PARENT_MIGRATION_FINAL_VERIFICATION.json`.

**정확한 순서: release → 기존 actor STOP → activation migration → 동일 run_gated.cmd로 1회 START → readback → 부모 run-pin 승인.** activation 전에 reload하면 `RecurringSigner.__new__`가 fallback을 영구 캡처하므로 금지한다. `parent_reload.py`는 migration/재시작 승인 두 개를 kill 이전에 검증하고, PID/birth/source/init/ledger/tunnel을 묶어 정확한 actor tree만 중단한 후 migration을 적용한다. 새 actor는 시작 cmd의 birth-ordered 자손이어야 하며 venv redirector와 native actor를 한 actor chain으로 구분한다. 실제 fresh marker/프로세스/터널/gate COMPLETED/runpin absent/loader_ok/activated를 readback한다. 실패 시 재시작을 반복하지 않는다.

이 bridge의 process I/O는 **offline injected tests**로 검증했으며 production reload/apply는 수행하지 않았다. 마커 signer_class는 factory 명칭이므로 실제 constructed signer 증명으로 쓰지 않는다. 후보 실제 signer construction 양성 및 잘못된 순서 fallback 음성은 보존된 테스트로 확인한다. 부모는 실제 배포 후 readback을 완료해야 한다.

초기 저자 및 여러 최소보정 CLI는 max-turn cap으로 종료했다. saved artifacts의 위 독립 실행 통과와 CLI 성공을 구분한다. 마지막 leaf-count 패치는 exact `claude-opus-5-5` tool-free JSON 출력(`../MIGRATION_LEAF_PATCH.json`)을 Hermes가 그대로 적용했다. `/tmp/patch_pr.py` Windows 경로 해석 실패로 미적용된 Opus PPID 패치는 원 tool payload를 `opus_ppid_transport_patch.py`로 보존한 뒤 부모 transport가 실제 실행했다. 계획/가짜실행이 아니다.

## 초기 저자 결과 (최종 보정 및 receipt가 우선)

Status: **executable migration + isolated full-apply proof delivered. Production untouched.** No apply, no activation
write, no run pin, no actor/cron/network/wallet action. Only new files were added under `migration/`.

## What it is
`migrate_activation.py` (check-only by default) replaces the historical `ACTIVATE_URGENT.py` producer. That producer
writes no `demand_facts/market_runtime/conditional/conditional_logic` pins, so the candidate `load_activation`
correctly refuses its output.
- Check (pure read, sqlite `mode=ro`): guard `51ed…`, the SAME ledger (init marker `81b8…`, init_id `220c8154…`, DB
  `40b3…`, 2 intents, spent 17.08882 / remaining 82.91118 tOKRW, unresolved `[]`), the SAME owner approval `cccb…`
  (not renewed, no new approval or budget), released ROOT sources == SOURCE_MANIFEST == pinned candidate, wrapper
  logic `c6f3…`/permission `5a5b…`, helper `54f3…`, native `56a5…`, archive `bcb8…`, b1 `f641…`, previous activation ==
  legacy `fde8…`.
- Apply writes ONLY the SAME `evaluation/recurring-trade-100/PARENT_ACTIVATION_C.json` (atomic). It keeps every legacy
  key/value and adds all load_activation pins plus permission/archive/manifest provenance, all from current RAW BYTE
  sha256. Apply requires an approval with `accepted:true` that is raw-bound to the check (`binding_sha256` covers sources,
  ledger, init, previous and planned activation sha). An approval is single-use.
- Post-install: every source is re-hashed, then the released runtime's own `load_activation` + `status` run in a clean
  `-I` subprocess. Any mismatch restores the previous bytes (exit 4). Receipt: `migration/receipts/APPLIED-*.json`
  (O_EXCL).
- `release-apply` wraps the existing `apply_release.py` and refuses `accepted!=true`. The existing schema has no
  `accepted` field, so the refusal lives here.
- `run-pin-approve --confirm c6f3…` is the ONLY writer of `STAGE/PARENT_RUN_ACCEPTANCE.json`. It needs the migration
  already applied plus the exact installed wrapper, and it is O_EXCL. Only accepted:false templates are delivered
  (`templates/`).

## 폐기된 초기 순서 가설 — 실행 금지 (상단 최종 보정 및 PARENT_COMMANDS.json으로 대체)

아래 release→reload→activation 주장은 signer construction 반례로 반증되어 폐기되었다. 초기 실패 추적용으로만 보존한다.
- `apply_release.py` lists `PARENT_ACTIVATION_C.json` as PROTECTED, so the migration must run AFTER the release.
  `check` blocks with `release_not_applied` before that.
- **Cached old actor.** `launch_gated.py --run` → `activate.py` imports `recurring_trade_runtime`/`market_runtime` once.
  `RecurringSigner.__new__` selects the route at construction, and `rg.recurring_signer` binds the approved sha and
  init_id in memory. So the new conditional routing only takes effect after ONE parent-approved actor reload AFTER the
  production release.
- Proven in the fixture: the frozen OLD runtime bytes (`5ee5…`) *accept* the migrated activation file, because the old
  loader only checks guard/runtime/b1/executor/init. Writing the activation before the reload would let old code run on
  new pins.
- `--apply` therefore refuses unless `logs/gate_marker.json.at` (written by the gated actor at start) is newer than the
  released files.
- **BLOCKER:** no supported reload command exists. `parent_restart.py replace` refuses a second replacement
  (`logs/REPLACED.json` exists; the one authorization is consumed). The parent must issue a NEW explicit one-shot
  replacement authorization, using the same `parent_restart.py` check/readiness/replace PID BIRTH flow. That flow keeps
  `launch_gated.py --run`, the forge gate cap1 (state COMPLETED, no new forge), the properSigner/RecurringSigner
  conditional routing and the existing tunnel 51876 / public URL. This is a reload of already-installed code, not a
  generation/forge/model install. None of it was done here.
- Not established from files: whether the live process re-reads the activation per request. The parent should treat the
  current in-memory routes as fixed until the reload.

## Tests (actual runs; logs in `logs/`, project `.venv` python 3.12)
| suite | result |
|---|---|
| `test_migration_full_apply.py` (real ROOT/T fixture: actual apply_release.py copy, real file copies, migration, loader/status, actual forge_gate run_pin/run_refusal, production mutation 0) | **2/2 OK** |
| `test_migration_phase.py` candidate-first (`MIGRATION_RUNTIME=candidate`) | **9/9 OK** |
| `test_migration_phase.py` ROOT runtime | **9/9 OK** |
| `test_apply_release_postforge.py` (inherits all 7 originals; overrides only the 2 pre-forge assertions) | **7/7 OK** |
| ORIGINAL `tests/test_apply_release.py` (unchanged) | **5/7**: the 2 failures assert the pre-forge "wrapper not forged" blocker; the wrapper is now forged |
| ORIGINAL affected35 baseline (SUITES argv) | **33/35** (same 2 mutable sold-journal failures as before) |
| ORIGINAL affected35 candidate (SUITES argv) | **32/35** (+ obsolete ACTIVATE_URGENT producer) |

Phase replacement map (originals stay unchanged and are reported as above, not hidden):
- `test_exact_release_activation_uses_existing_init_and_preserves_cap` → `ProducerPhase.test_old_producer_superseded_then_migration_activates_same_init_and_cap`.
  It reproduces the old producer's `load_activation_none_after_write` and then migrates. Checks: same init, spent 0,
  remaining CAP, owner approval unchanged, real RecurringSigner bound to the init. Plus loader negatives (missing,
  empty, non-JSON, accepted false, mismatched init / init-marker swap, cross-source helper, cross-source wrapper list,
  missing key, legacy shape, tamper of 7 deps) and migration refusals.
- The 2 sold tests → `SoldPhase` + `VerticalFrozen`, on sha-pinned immutable snapshots in `fixtures/` (the journal is
  the saved `correction/fixtures/Gee21123c.live.56f5…` snapshot). The live journal gained a second real SIGNED unit,
  u-249edf670599 (o-bf5fce8d36aa). Its proof comes ONLY through the real `rt.refresh_sale_proofs` path (sealed
  commitment + SIGNED journal + checkout hash). Negatives: original 2 rows → `conflicting_offer` (the preserved baseline
  failure); tampered checkout hash → no proof + block; missing fact → `unresolved_checkout_reservation` + worker refusal;
  unsold SIGNED → block. No blanket SIGNED bypass, no assertion removed.

Fixture caveat: `PARENT_FROZEN.json` holds absolute real-ROOT keys. The full-apply fixture rebases them key-for-key
(identical values, asserted) and sets `FROZEN_FILE_SHA` to the rebased file's sha in the runner. The fixture lives in
`%TEMP%` (MAX_PATH) and includes copies of `.kit` files; it is deleted after the run.

## Parent pending (in order)
1. Re-run the delivered tests (see `PARENT_COMMANDS.json`).
2. `release-apply` with an accepted:true release approval.
3. NEW one-shot actor-reload authorization + reload (blocker above).
4. `approval-template` → review → `approve --confirm <binding>` → `--apply`.
5. `status`.
6. `run-pin-approve` (parent final).
7. Cron restoration stays parent-only.
