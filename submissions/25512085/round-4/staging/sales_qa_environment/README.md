# Sales QA: verified Python module path and static tables

This is a **candidate test environment**, not an installation or a Forge
approval. Run from the repository with an explicit inactive candidate path:

```powershell
python -B -X utf8 submissions/25512085/round-4/staging/sales_qa_environment/validate.py <logic.py> focus
python -B -X utf8 submissions/25512085/round-4/staging/sales_qa_environment/validate.py <logic.py> full
```

Aquarium runs the test in a temporary directory with a fixture wallet. Socket
access and process creation from the QA process are denied. Only the supplied
candidate and test driver go to the VM. QA cases, stock fixtures, customer
utterances, and expectations stay on Aquarium. Only counters, bounded case
identifiers and hashes are returned. `focus` is explicitly a diagnostic of the
six previously failing cases. `full` runs the unchanged 753-case selection.

The adapter refuses a changed operating base, QA manifest, harness source,
or static table. It creates a scratch copy of the QA package, adds the verified
table to its manifest, and supplies `__file__` to both executions of the verified
handler. The static table sits two directories above the handler under
`app/market-control/`, as expected by the production code. The case oracle,
inputs, expected checkout payloads and matching logic are unchanged.
No blanket `builtins.__file__` patch is used.

**Before fixing the six sales cases:** exact earlier dish candidate `43356831…`,
QA manifest `4ec73fe496bf0bdb2a96e67c11feb13dbe0daa1a84874011a652a271793e909f`.
On 2026-12-08 at 19:48:34 KST, all 753 cases executed (97.6 s). Six failed:
one wrong issuance, two case execution errors, three response conditions.
36/36 expected issuance cases matched; no banned reply or obsolete pack label.
This reproduces the previous 747/753 diagnostic without changing any
case expectation. The operator manifest `b09aa83b…` and operating tool were not modified.
