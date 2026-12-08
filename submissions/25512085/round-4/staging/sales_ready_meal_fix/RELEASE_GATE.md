# Sales release gate — withheld (2026-12-08 KST)

Only the reviewed dish-lookup correction was considered. The operating sales
logic is `3a49f3e2…`; the inactive corrected logic is `43356831…`. No
permission, price, policy, production file, queue or active pointer was changed.

- The unmodified pinned operator `regress.py` (`b09aa83b…` manifest) was
  invoked in full mode on the exact candidate clone. It stopped before its
  cases: `evaluate:118` executes the candidate without `__file__`, needed by
  its static-table loader at `logic.py:48`. The active v90 source has the same
  error when run through this entry point. This is **not** a release pass.
- As a separate diagnostic, the same pinned case data, assertions and handler
  bytes were run with the module filename supplied inside scratch and the
  verified external static table at its expected relative path. All 753
  cases ran for the candidate. 747 passed; 6 failed. Of 36 expected issuance
  cases, 36 matched. One **different** no-issuance case was flagged; no
  obsolete labels or banned phrases were reported.
- Each of the 6 was then individually run against the live-version source
  and corrected source in the same scratch diagnostic. Results matched in
  both arms. `utterances-13`: expected no issuance, QA flagged wrong issuance;
  `evidence-250` and `banned_corpus-28`: case execution failure;
  `packs-3`, `tofu-2`, `tofu-3`: required response conditions not met.
  Do not infer that the active source would have passed all other 747:
  its full diagnostic aborts at the known `dish` exception.
- These are fixture results with a no-payment wallet, not real customer
  transactions. They do not invalidate the separate 300/300 original-turn
  replay result, but they prevent treating it as a full release gate.

The approved runner needs a reviewed way to supply the external static table
and module path. The issuance and other case failures require separate
diagnosis without changing the fixture expectations to force a pass. Do not
publish this candidate based on the diagnostic or the earlier 300-turn set.
