# Next stage: owned integration for `scope_restock_100a` (engineering brief, not started)

Status: source-only first checkpoint done; overall task INCOMPLETE. Today a production new SKU CANNOT be bought:
`AmendmentLedger.record_official_decision` is INERT and trigger `market_decisions_official_pending` aborts any
non-fixture decision insert. No scope market-model generation has run, no candidate was chosen by the market AI, no
authenticated fresh inventory/quote exists, no native official new-tool same-quote success exists.

## Hard rules
- No caller `official=true` / `invocation={'official': True}` switch is accepted anywhere. Official provenance may only
  come from the server-owned review invocation (lease + nonce) inside the runtime process.
- No parent- or engineering-written SKU choice, price or resale algorithm. The market AI decides SKU, cited obs, resale.
- Parent owns actor change and forge. Tool name `scope_restock_100a`: max 1 original + 1 correction (gate
  `SCOPE_EXPANSION_1575830041672032368/scope_forge_gate/v1`). Old exhausted gate `FORGE_ONCE_1575716834458468373` untouched.
- Production migration (`scope_apply.py --migrate`) only after generation acceptance AND this integration's acceptance.

## Names/paths (from corrected schemas, `scope_amendment_guard.py`)
- DB `<ROOT>/.kit/recurring_trade_100_v1.sqlite3` (same authority, init `220c8154419839e0ba505ae653543794`), anchor `<db>.amend1.json`.
- Tables: `scope_amendment`, `amend_revocations`, `snapshots(kind in catalog|demand)`, `market_decisions`, `amend_intents`, `amend_outcomes`.
- Provenance: `official-http:https://market.ourolabs.ai/api/catalog`, `owned-collector:demand_facts.collect`,
  `official-market-ai:scope_restock_100a` (decision), `fixture` (tests only).
- Decision schema `scope-amendment-market-decision-v1` (`DECISION_KEYS`); preintent `scope_amendment_records/amend_intent_<cyc>.json`,
  schema `scope-amendment-preintent-v1` (`PREINTENT_KEYS`, incl. `market_decision_id`, `market_decision_sha256`).
- Freshness: snapshots/decision <= 1800 s (`SNAPSHOT_MAX_AGE`), demand obs <= 86400 s; admission elapsed spacing >= 1800 s over both routes.

## Staged changes required (root functions, current names)
1. Snapshot + official decision writer (server-owned context)
   - `recurring_trade_runtime.review(root, send, collect, ...)`: inside the held `LEASE`, call
     `AmendmentLedger.record_snapshot('catalog')` (own fetcher `official_catalog_get`) and `record_snapshot('demand')`
     (`owned_demand_collect`) before the prompt; pass snapshot ids/shas into facts.
   - Parse the market AI's nonce-bound final reply (`_final_sha(nonce, text)`) for a decision object; replace the INERT
     `record_official_decision` with a writer that accepts ONLY an invocation token minted by `review` (lease file
     identity + nonce + final sha, verified in-process), never a caller argument. A new parent-accepted migration must
     replace trigger `market_decisions_official_pending` with the equivalent owned-binding check.
2. Signer composition
   - `recurring_trade_runtime.signer(guarded, official)` / `base_signer_class`: wrap the existing chain with
     `scope_amendment_guard.amendment_signer(recurring, official, approved_tool_sha256, init_id, record_sha256,
     unit_settled)` (`unit_settled` = `recurring_trade_runtime.unit_settled`). Old routes must stay byte-identical in behavior.
   - `recurring_trade_runtime.call_hook` / `conditional_call`: dispatch `scope_restock_100a` through
     `scope_routing.precheck(root, ledger, args)`; `status()` / `_compact()` must report `AmendmentLedger.global_snapshot()`
     (rg snapshot alone overstates remaining after a new-route buy).
3. Source context transport to the current official Mind
   - `kit.WORLD` + `kit.FORMAT` unchanged. Add the facts (snapshot ids/shas, cited obs) via the existing
     `review_context(root, events)` path only for the nonce-bound operator review.
   - `scope_launch_gated.py --run` today ONLY installs the forge gate on `kit.Toolbox`; it does NOT transport
     `MARKET_GENERATION_BRIEF_scope_restock_100a.md` or archive bytes. The official wrapper must read the exact immutable
     sources (`tools/.deprecated/safe_restock_100@5/logic.py`, `scope_quote_gate.py`) through a bounded, sha-checked
     approved path reader or task-local trusted operator context; design and accept that before launch.
4. Dependency pins: every entry in `scope_routing.DEPENDENCIES` (recurring_trade_guard, gas_budget_guard,
   recurring_trade_runtime, demand_facts, conditional_restock, market_runtime, restock_price_integration, archive5,
   generic_sku_checkout@6, safe_restock_100, demand_quote_guard_100, generic_sku_checkout) must be re-pinned in one
   reviewed change when root files above are edited; `scope_apply.py --check` must stay ok against `SOURCE_BASELINE.json` (re-baselined by parent).
5. Checkout / cost / pricing registrations (else HOLD via `scope_routing.checkout_readiness`)
   - native generic checkout journal (`tools/generic_sku_checkout/permission.yml` write list, `demand_checkout_records/{sku}.json`),
   - price registry (`adaptive_price_bounds.json`) and price-integration scope (`restock_price_integration._allowed`,
     `evaluation/recurring-trade-100/OWNER_APPROVAL.json`) for the market-AI-chosen SKU only, with cost basis from the
     same accepted quote. Root 4-module wiring / native checkout price registry: PENDING.

## Acceptance tests for this stage (red first)
caller `official` flag refused; decision without review lease/nonce refused; decision replay refused; snapshot older
than 1800 s refused; old 27 + scope 31/12/6 still green; old route behavior unchanged; global_snapshot used by status.
