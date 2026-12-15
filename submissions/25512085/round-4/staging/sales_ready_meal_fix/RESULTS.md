# Ready-meal `dish` fix — candidate validation, not a deployment

The staged `logic.py` is the active sales v90 source with **one leading
space removed**: the dish lookup no longer depends on the optional small-pack
filter. SHA-256: `43356831beb79044c1c49d418b137d9e7cc0b6f006e4ca16c92e15ae31e37eb2`.
The unchanged operating source is `3a49f3e20509d0a8784d94ac191eb354f0da50d33e01a9ea7e4cca029cfa7503`.
The version-90 metadata in the replay clone is for comparison only. Do not
overwrite an existing operating version or reuse this result as a publish receipt.

## 2026-12-08, Aquarium

The pinned `original` set from the preceding failed replay was unchanged.
All 300 distinct request texts matched real requests on the VM. Fixture stock,
wallet, historical labels, clocks, rules, and static tables were identical
across all three arms. No customer text was exported. Finish: 19:26:56 KST.

| Replay arm | Completed | Errors | Mock signatures | Wrong or missing checkout |
| --- | ---: | ---: | ---: | ---: |
| Unmodified sales v90 + supply v4 | 281 | 19 | — | See previous failed replay |
| Corrected sales + supply v4 | 300 | 0 | 2 | 0 |
| Corrected sales + supply v5 | 300 | 0 | 2 | 0 |

Both corrected arms recovered all 19 failures. The original 281 successful
responses were unchanged; the corrected arms matched on all 300, with zero
checkout differences and zero wallet payment calls.
Corrected sales **test clone** bundle: `c9b465170a74fc8e3d7c997457d70440d24fc6df07ecba354ab6f06efdeb449f`.
Sales-specific local cases also cover no pack, with or without a dish,
small-pack filtering, absent named dish, and reproduction on the original code.

Supply v5 AppContainer repeat: 19:25:57 KST, bundle
`f550577cb34526a72d5051870db8e7170d99ab05709149e95632a9c61e137614`,
stock v8 dependency, 22 cases passed, `paid=0`, LOCAL SERVICE, capability count
0, Job active-process limit 1, exit 0. Evidence on Aquarium:
`C:\ProgramData\AquariumForgeClone-55825fa800dc4cffa1959521812e9505`.
Aggregate SHA `914218bcedc70a864be4abf76d7653668d1941cf625d3652ced51594fcba38e8`;
runner report SHA `76842284952e7d500bfd1a1e86f0cd8a51547108fa3ea364564ad738f92f7700`.

Active registry after verification was unchanged: original sales v90, supply
v4. This replay passed **with the corrected sales source**, not on the still
running sales code. The AppContainer run tests supply v5, not a separately
published sales bundle. The sale tool's full release QA is outside these checks.
