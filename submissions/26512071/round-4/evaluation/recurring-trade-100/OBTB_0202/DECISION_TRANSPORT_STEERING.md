# Latest parent steering (overrides earlier 188-count input)
Actual parent-collected fresh input now exists:
- BATCH/MAIN_PUBLIC_SOURCE_SNAPSHOT_1795792560.json: current official catalog 5629 raw
- BATCH/MAIN_CURRENT_BUYER_POSTS_1795792582.json: ALL actual public role=buyer forum pages since21211, 185 aggregate posts, cursor21540.
Forum cursor and monitor ledger cursor are DIFFERENT namespaces. Do not conflate.
Use these fixed source files for --prepare-decision, not stale188 snapshots. Model interprets raw buyer text (no keyword-based demand selection). Avoid entire5629 catalog prompt: two model stages: Model selects exact product search terms/candidates from raw posts -> code literal search/join on fixed catalog -> Model chooses exact SKU/qty/resale. Completed purchases/reviews are not new demand; unmet need from other-shop stockout/mismatch is not equal to refusal of our product conditions. Model interprets, code rejects safety only.
Parent reexecuted original35/27/31 suites all0 and source pins match. No join/login: read-only existing Model-in-Actor RPC first. --execute actual authenticated in-memory ctx integration is mandatory, not another noauth placeholder.
