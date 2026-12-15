# Owned-runtime test signing isolation (not activated)

## Patch

- `market_runtime.installed` adds a subclass of the existing memory toolbox. Its `run(name, mode, args=None, d=None)` enters the guarded signer's trusted scope using only the parent `mode == 'test'`, then delegates unchanged to the memory/official implementation.
- `GasGuardedSigner.test_capabilities` uses per-instance `threading.local`, restoring the previous value in `finally`, including nested calls and exceptions.
- `grant` delegates exact arguments to the official grant, then adds `trusted_test` to the server-owned capability record. No request JSON can change this metadata. HTTP signing threads consult the capability record, not their own thread-local mode.
- Test capabilities reject `sign` and `sign_jwt` before wallet access. For `pay`, a copied request forces `testing=True` through the official `Signer.do`; expiry, operation, role/key presence and principal pay-limit checks remain official. The result is the official zero hash, without RPC, signature, sent-payment entry or guard-ledger admission.
- Ordinary live-capability behavior is unchanged. The previous financial guard body from `if req.get('op') != 'pay':` through the end of the source is text-identical to the saved pre-patch source; the manifest records this assertion. Existing live request `testing` semantics were deliberately not broadened or redesigned.

This is a signer capability boundary, **not an OS sandbox**, filesystem isolation or a network prohibition. Self-tests still need isolated state and fixtures. Ephemeral test signers remain suitable for positive cryptographic tests; no genuine key is exposed by this patch.

## Evidence

`evaluation/test-isolation-20261125T104009/` contains pre-patch source snapshots, RED reproduction, final GREEN output, complete regression outputs, minimal diffs and SHA-256 manifest.

- RED: the actual installed Toolbox.run test-mode boundary allowed both signing operations with caller `testing=False`; the regression failed with `[] != ['sign', 'sign_jwt']`.
- GREEN: all six isolation tests pass, including real official signer HTTP transport, concurrent normal grants, nested/exception scope restoration, caller flag tampering, exact grant delegation and checked mock payments.
- Runtime + operational memory + UTF-8 wrapper regressions: 34/34 pass.
- Existing gas guard regressions: 27/28 pass. The sole failure is the now-obsolete method-identity assertion at `evaluation/gas-guard-opus/test_slice3_integration.py:87` (`self.Signer.grant is kit.Signer.grant`). Capability tagging necessarily overrides grant. The new delegation test verifies exact arguments and preservation of every official capability field instead. That pre-existing test was not modified under the new-tests-only ownership restriction. All financial validation, ledger, multiprocess, pay, signing and transition tests pass.

## Repeat verification

From the submission root (no startup or activation):

```bash
.venv/Scripts/python.exe -m unittest evaluation.test_signing_isolation evaluation.test_market_runtime evaluation.test_ops_memory evaluation.test_forge_utf8_runtime -v
.venv/Scripts/python.exe -m unittest discover -s evaluation/gas-guard-opus -p 'test_slice*.py' -v
```

The second command currently retains the single stale identity assertion failure above. Parent/owner should update that assertion to the tested delegation contract rather than weakening production tagging.

No production wallets, checkout authorities, financial state or official source files were changed. No operating-model/provider change, live API/model call, process restart, activation or tunnel change was performed. Source installation requires a separately owned activation after the stale test assertion is reconciled; the currently running process remains unchanged.
