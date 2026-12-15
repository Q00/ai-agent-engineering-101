# Staged diagnosis: Windows forge output encoding

## Proven cause
Read-only `process_manage log` on live session `proc_e489f94f3e52` exposed the preceding exception hidden from `logs/agent-kit.log`: at 20:20:41 and 20:22:01, Python312 `subprocess.py:1599 _readerthread` (`buffer.append(fh.read())`) raised `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xc1 in position 178: invalid start byte`; 20:23:19 also showed position738. The subsequent logged `NoneType.splitlines` is secondary.

Official `scripts/round4/agent_kit.py:314` sets PYTHONIOENCODING=utf-8 but :316 launches the runner with `-I`. Isolated Python ignores PYTHON* environment variables. Windows child stdout therefore defaults to CP949 while the parent explicitly decodes UTF-8. Non-ASCII output can kill the Windows reader thread, leaving `p.stdout=None`; :318 calls `p.stdout.splitlines()`. This is a runtime boundary defect, not a Terra text-action parsing failure. Switching to the market model desk alone cannot fix it.

## Executed offline proof
Use the student `.venv/Scripts/python.exe` (3.12.10):

```
evaluation/none-splitlines-diagnosis/repro.py
```

Result: `RED_REPRODUCED`, real child reader UnicodeDecodeError, traceback through unchanged official `Mind.run_once:562 -> Toolbox.call:387 -> Toolbox.run:318`, exact AttributeError, no notes file. Receipt: `run-f115af017960/receipt.json`.

```
evaluation/none-splitlines-diagnosis/repro.py --candidate
```

Result: `GREEN`, no thread errors/exception, official write_note reached and persistent file reread by Mind.notes/context, kit subprocess reference restored. Receipt: `run-504fa55e8149/receipt.json`.

The harness uses unchanged official classes/functions extracted by AST, exact live market_read logic/test/permission copies with source hashes and latest captured market_read args ts1795519480. A tool-local synthetic httpx module supplies Korean fixture bodies without network; tokens/addresses empty, no wallet construction or signer capability. It invokes the real official forge_runner.py subprocess. The absent failing raw action/body cannot be reconstructed exactly: official Mind logs only after successful dispatch and truncates source. Therefore this proves the observed exact mechanism using exact live source, NOT a complete historical payload replay. No generated live tools were executed.

`test_hook_scope.py`: 3 passed (exact runner-only insertion and preserved kwargs; other commands unchanged; exception cleanup).

## Minimal owned repair proposal (NOT installed)
Staged `forge_utf8_candidate.py` provides a context manager that temporarily replaces only `kit.subprocess` with a delegating proxy. Its run intercepts only the official argv shape whose third element resolves to kit.RUNNER:

```
[python, '-I', runner, ...] -> [python, '-I', '-X', 'utf8', runner, ...]
```

It leaves the real subprocess module, other commands, official source and generated artifacts unchanged. It preserves `-I`, all permissions, input, timeout, UTF-8 decoding, exceptions and return values. It is compatible with either model backend. Parent/migration worker can install an owned copy and wrap the existing official invocation:

```python
import forge_utf8_runtime  # approved owned copy of staged candidate
with forge_utf8_runtime.installed(agent_kit):
    agent_kit.main()       # inside whatever existing model/bootstrap context is used
```

Do not replace this with `(p.stdout or '')`, error-ignore decoding, a generated-tool patch, or PYTHONIOENCODING-only changes: those hide or retain the defect. No live activation, restart, payment, signer, nonce or key access was performed.

## Missing memory is a real functional failure
Production notes.md was absent. Parsed production react rows contained no write_note or sleep actions in the examined snapshot, despite repeated reads/forges and failures. An exception aborts the run before the model can reach later note/sleep actions, then Mind.loop schedules another fresh run; only notes/tools carry across runs. Offline green proves the persistence mechanism works once reached, not that the live model has begun writing memory. After approved activation, require a fresh genuine write_note action plus next-run context consumption; file existence alone does not demonstrate learning or profitability.

## Scope
Only this unique evaluation directory and its immutable run subdirectories were created. No live project source, launcher, agent config, terra_runtime, tools, notes or logs were edited. No live process was controlled. Shared official source hashes matched before/after each reproduction. A separate worker's incoming market-desk migration is outside this diagnosis.
