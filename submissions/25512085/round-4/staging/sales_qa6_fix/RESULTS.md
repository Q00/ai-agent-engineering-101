# Six sales regressions — inactive candidate, 2026-12-08 KST

Starting point: the ready-meal correction `43356831…`, which failed six
of the existing 753 cases. No case, rule, expected issuance or response
invariant was changed. No customer messages were exported.

| Cases | Finding and correction |
| --- | --- |
| `evidence-250`, `banned_corpus-28` | The market-notice helper could return a deferral with no reply to a caller that needed concrete lines. The caller now requests the unavailable-item response; standalone deferral is unchanged. |
| `utterances-13` | The buyer asked not to pay before checking the conditions, but the sign gate allowed issuance. The explicit deferral now blocks signing and returns stock details. |
| `packs-3` | The empty catalog-result branch gave a generic stock notice for a numbered pack request. It now explains that a matching pack specification and stock could not be verified. |
| `tofu-2`, `tofu-3` | A rejected tofu variety caused the entire tofu offer path to be skipped. Distinguish the chilled-tofu and stew-alternative requests from blanket refusals; leave actually stocked chilled tofu on the inventory path. |

Aquarium results for exact `logic.py` SHA-256
`c413a8a597d3c802c31b00f63d17c2dbc2fbac2807d9e30a1ade0fcd3ae85dc1`:

- Focused: six cases, six passed (23:29:08 KST).
- Full: 753 cases, 753 passed (23:31:24 KST, 115.428 s).
- 36 expected issuance cases and 36 matches; wrong issuances 0, missing 0.
  Banned replies and obsolete pack labels both 0.
- Test bundle: `1ba046b5b821c5b208ab547828c661991e6a9e25d7fa80bd30d73e0259455626`.
  Scratch QA manifest `4ec73fe496bf0bdb2a96e67c11feb13dbe0daa1a84874011a652a271793e909f`;
  immutable operator manifest `b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8`.

Reproduce with `../sales_qa_environment/validate.py` and this directory's
`logic.py`, first `focus`, then `full`. The fixture wallet is not a live
payment channel. This was not a production publication or approval, and
the corrected QA loader was used only in the isolated test environment.
