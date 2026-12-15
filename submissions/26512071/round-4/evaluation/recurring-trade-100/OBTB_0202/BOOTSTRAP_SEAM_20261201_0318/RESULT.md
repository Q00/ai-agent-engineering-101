# BOOTSTRAP_SEAM_20261201_0318 — RESULT (source-only candidate, NOT deployed, NOT production-ready)

**What was built:** `bootstrap_candidate.py` is an opt-in seam that the parent can call. It is not installed anywhere. Order of use:
1. The parent installs the corrected candidate HMC (`candidate_hold_maintenance.install`).
2. The parent calls `bootstrap_candidate.install(...)` and supplies the activation (in state_dir), key bytes, a signed acceptance, the shop_url, and its own service signer class and runtime_ref.
3. The parent passes the returned `cmd_run` as `install_hook(after=...)`. It wraps the original `cmd_run`.

During the call, the seam wraps only `kit.Mind` and `kit.serve`, which candidate HMC does not pin, and restores both afterwards. The runtime binds when the SDK constructs Mind, using the HOLD-guarded toolbox. `SaleRuntime(hold_ext=chm).load()` registers an extension phase and rebinds nothing. `serve` gets `service_app` over the same HOLD app, and only when the state is COMPOSED. If anything fails, the state is HOLD and the kit is untouched.

**Tests (actual output in logs/):**
- `test_bootstrap_candidate.py`: Ran 12, OK, exit 0 (`logs/test_run1.txt`). Fixture is synthetic and ephemeral: temp root, fake Market, ephemeral key, FIXTURE price and clock. It uses the real candidate HMC install, which is rolled back afterwards.
- Regression `test_hold_identity_dispatch.py`: Ran 1, OK (`logs/regression_test_hold_identity_dispatch.txt`).
- Input source hashes before and after are identical (`logs/source_hashes_*.json`), and the in-test check is also stable.

**Implemented and tested:** see `RESULT.json` `implemented_and_fixture_tested`. This covers:
- the exact order trace;
- HMC refs and `_BOX_GUARDS` staying identical;
- HOLD remaining the default, and the signer not being unwrapped;
- rejection before any capability is created, with zero SaleRuntime constructions, for missing activation, bad price, bad price source, URL, key, acceptance, root, production mode, and non-candidate HOLD;
- bind-time re-validation, which keeps HOLD.

**NOT_TESTED / blockers:** see `RESULT.json`. These include:
- the real Mind constructor, real `cmd_run`, real serve/uvicorn, and real `install_hook` wiring;
- the end-to-end HTTP sale through this seam;
- the production positive path.

`PARENT_HOLD_LAUNCH` still installs the root `hold_maintenance`, not the candidate HMC. The SDK ctx has no shop_url; the seam sets it from the HMAC-bound parent value with `setdefault`.
