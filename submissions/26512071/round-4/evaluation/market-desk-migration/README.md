# Market model desk + Windows forge UTF-8 readiness

## Installed on disk, not activated by this worker

- Only `agent.json.llm` changed: `{"base":"market"}`. No private key/model placeholder.
- Launcher selects `market_runtime.run_official`. Exact official v5.1 Model constructor/complete uses market.base + `/llm/v1`, `model=market`, and fresh `ctx['tokens']` on every call. The server selects the actual model.
- Owned `MarketModel` inherits official Model, validates desk-only config/context and strips arbitrary transport-error bodies. It does not implement auth, HTTP, token storage, provider retries or fallback. Three explicit reasons survive: `not_on_class_list`, `agent_not_alive`, `not_the_kit`; other failures become `model_desk_request_failed`.
- Existing bounded bootstrap loader/profile remain unchanged. The supported goal is injected once into a config copy. Official Mind.context/run_once/loop and first system WORLD+FORMAT are unchanged.
- Scoped `forge_utf8_runtime` is the approved diagnosis candidate with only its docstring relabelled. It intercepts only official `kit.subprocess` runner argv and adds `-X utf8` after `-I`. Standard-library subprocess module, other programs, permissions and generated artifacts are untouched.
- Existing `terra_runtime.py` and historical model receipts remain preserved and unused by the active launcher.

## Verification

- `red-model.txt`, `red-wiring.txt`, `red-utf8.txt`: expected test-first failures.
- `suite-initial.txt`: preserved failed direct suite invocation; evaluator imports lacked the prescribed evaluation PYTHONPATH; two old pre-opening assertions assumed no wallets/tools, and the historical Terra integration initially read newly migrated config. These were repaired without changing shared runtime or tool artifacts. Tests now use explicit frozen historical config, the selected market startup, isolated fixtures and live-appropriate no-mutation checks.
- `full-suite.json`: first full `strategy_candidate/verify_all.py` PASS, **89 unittest +4 additional checks**, with strategy/marketing replay.
- `production-utf8-repro.txt`: unchanged official AST-extracted Toolbox/Mind and real forge_runner subprocess, exact copied live market_read source, captured args and explicitly synthetic Korean HTTP body. Installed production UTF-8 module was supplied as the harness candidate. GREEN: no reader errors/exception, write_note persisted and was reread, subprocess references restored. Fixture root: `evaluation/none-splitlines-diagnosis/run-186e303a1c33/receipt.json`.
- No real model, live join, wallet/key read, signer, payment, restart or billing change performed. Default launcher check is capability-free. Existing known dependency warnings remain historical/environmental, not green production claims.
- `before-manifest.json`, `after-manifest.json`, `audit.json`: exact frozen source hashes, reviewed-candidate/installed AST equivalence, and llm-only config assertion. Generated-tool files may change concurrently under the still-running old agent; those deltas are reported explicitly, not attributed to migration or overwritten.

## Exact parent activation interface

Working directory:
`C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4`

Readiness:
```bash
.venv/Scripts/python.exe launch_round4.py
.venv/Scripts/python.exe -m unittest evaluation.test_market_runtime evaluation.test_forge_utf8_runtime -v
```

After exact process/tree ownership and issued-authority continuity checks, parent replaces only the authorized live kit process. This child does not stop it.

```bash
.venv/Scripts/python.exe launch_round4.py --live
```

Owner input is the existing hidden `getpass`, never a literal claim in argv/source/log/chat. A parent holding the private claim in memory can supply the getpass result in the same process and call launcher.main(). Alternatively, after checking opening and current directory-card gates independently, call `market_runtime.run_official(ROOT, private_claim)`; this bypasses launcher's opening/directory gate, not profile/config validation.

Nickname `kimchyoungman`, shop-only; A2A18940, app18840, existing official tunnel options. Keep the same directory, wallet and generated tools. Check ports/old tunnel ownership before replacement; this wrapper does not promise that newly opened official tunnels retain the previous URL.

Activation acceptance: fresh own registration; actual market-desk response or sanitized exact rejection; public own card/app; new official forge/run with no encoding failure; genuine write_note followed by its next-context read. Paid settlement and improved performance remain separate gates. No personal-key/CLI/Terra fallback on denial. Disk-ready does not stop personal paid calls in the currently loaded old process; parent must activate promptly.
