# Independent parent counterexample (not a business-policy replacement)

`parent_boundary_probes.py` ran through actual SDK Kit -> staged signer -> FakeRPC with ephemeral fixture wallets. `PARENT_BOUNDARY_PROBES.json` observed two confirmed old/new admissions at times 1800001799 and 1800001801, only 2 seconds apart, because the 30-minute slot changed. User requires review >=1800 seconds, not merely different aligned slots.

Required bounded engineering correction: retain frozen original guard bytes, but append SAME-DB global BEFORE INSERT enforcement for both original and amendment admissions comparing actual created time against max created over both tables. Preserve the slot uniqueness constraint too. Reject clock regressions and spacing under1800; positive exact1800 and cross-boundary negative both route orders. Independent probe should then show second_admitted=false. This is a safety requirement, not SKU/demand/price strategy.

Do not patch original production guard or weaken existing tests; parent will re-run original27, amendment suite, concurrency and this boundary probe. Earlier successful spacing-slot tests did not cover this requirement.
