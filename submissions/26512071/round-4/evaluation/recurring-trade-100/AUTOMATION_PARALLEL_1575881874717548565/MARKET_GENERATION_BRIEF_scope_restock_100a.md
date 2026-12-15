# Official market-AI generation brief: `scope_restock_100a` (SHA-pinned wrapper, new name)

Status: **source-only correction brief; not accepted for live purchases.** The original admitted forge failed before its self-test ran: the owned SDK dispatch incorrectly applied production checks to `run(name, 'test', args=None, d=SDK temporary directory)`. This transport defect is now corrected and independently tested through the actual SDK forge/runner. Do not misdiagnose it as a reason to replace the executor with a HOLD-only stub. The staged nonce-bound `OwnedLedger` integration has passed parent checks; the base writer remains inert until accepted migration. The correction must retain the full original quote/pay/confirm path and be capable of a genuine isolated positive with a valid owned decision. No production purchase is authorized here.

The official market model authors this tool through `kit.Toolbox.forge`
inside `scope_launch_gated.py` (gate `SCOPE_EXPANSION_1575830041672032368/scope_forge_gate/v1`: 1 original forge,
+1 correction only after parent writes `PARENT_CORRECTION_ADMISSION.json`). Engineering (claude-opus-5-5) did NOT
author the wrapper; if the official model is not available, nothing here counts as authoring success.
Generation has zero money: the gate blocks every non-test run until the parent pins the exact `logic.py` sha.

## What to forge (exact)
- name `scope_restock_100a`, permission EXACTLY
  `{network:[market.ourolabs.ai], write:[scope_amendment_records], identity:[shop], wallet:[pay], pay_limit:100000, timeout:120}`
- `logic.py`: hash-pinned exec of the ORIGINAL archive `tools/.deprecated/safe_restock_100@5/logic.py`
  (sha256 `bcb86da03c15512ea1fbb8a24606963bc428d6b05e9f94c9f496b04d6953bc8c`), applying ONLY exact-count
  (`src.count(anchor) == 1`, else HOLD) textual replacements, and the SHA-pinned stdlib helper
  `scope_quote_gate.py` (sha in ENGINEERING_RECEIPT.json) exec'd like demand_quote_guard_100 execs conditional_restock.
  Do not modify safe_restock_100 v8, demand_quote_guard_100@1, archive5 or generic_sku_checkout.

## Archive5 constraints that block new SKUs (identified from the pinned bytes)
| archive5 line | constraint | required replacement in the new wrapper |
|---|---|---|
| `S={'Ge7c7a1f6','Gee21123c','Gfb75cab6'}` + `if sku not in S` | original 3 SKUs only | refuse `sku in S` (original route), otherwise accept the market AI's exact catalog SKU (guard re-checks catalog snapshot) |
| `M='recurring-procurement-100-v1'` + `a.get('mandate_id')!=M or max_tokrw!=100 or go is not True` | same mandate / 100 | keep unchanged (same authority, no new budget) |
| preintent path `restock_records/restock_intent_<cyc>.json`, schema `restock-preintent-v1` | original guard's contract | write `scope_amendment_records/amend_intent_<cyc>.json`, schema `scope-amendment-preintent-v1`, add `amendment_id`, `catalog_snapshot_id/_sha256`, `demand_snapshot_id/_sha256`, `demand_obs`, `conditions` (null when not stated) exactly as `scope_amendment_guard.PREINTENT_KEYS` |
| unresolved scan over `restock_records/restock_intent_*` only | blind to the other route | scan BOTH `restock_records` and `scope_amendment_records` results; any non-SETTLED => `unresolved_outcome` (the DB triggers enforce this anyway) |
| `deadline=min(float(expiry),now+120)...` (S3 pending deadline anchor) | non-finite expiry bug | same OLD->NEW replacement as safe_restock_100 v8 |
| `w=_gate(...)` insertion point after the authorization line (as demand_quote_guard_100 anchor A+B) | no demand/condition check on the same quote | call `scope_quote_gate.quote_gate(dm, u, total, qid, deadline, gr)` on the native variables; any reason => fail |
| `demand_checkout_records/{sku}.json` conflict check, `proof()` | per-SKU unsold / checkout journal | keep unchanged semantics; new SKU journals must be registered by the generic checkout first (else HOLD) |

## Flow (must remain exactly)
authenticated `/api/inventory` (stock_held) -> `/api/chain` credit_wei -> authenticated `POST /api/supply {sku, qty:1}`
(402 quote: `total == goods + storage + fees`, payee `to/data/wei` taken ONLY from this response; no caller quote,
cache or payee) -> owned reject-only `quote_gate` -> exclusive preintent -> original `k.pay(to, wei, data, role='shop')`
(routes to `ScopeAmendmentSigner` on the same authority) -> `POST /api/supply {quote, tx_hash}` confirm -> inventory reflected.

## Market AI decides (engineering never does)
Demand interpretation from the cited source observation ids (vendor pitches, refusals, old history are not demand),
exact catalog SKU, and resale credits. Unstated grade/budget/life stay `null`.

## Correction (finalize): market decision binding, INERT writer, elapsed spacing
- Preintent `scope_amendment_records/amend_intent_<cyc>.json` (schema `scope-amendment-preintent-v1`) now also carries
  `market_decision_id` (int >= 1) and `market_decision_sha256` (64 hex), exactly `scope_amendment_guard.PREINTENT_KEYS`.
  They must name one `market_decisions` row (schema `scope-amendment-market-decision-v1`, `DECISION_KEYS`) whose
  sku, catalog/demand snapshot ids+shas, obs and conditions equal the preintent's; each decision is usable once.
  The wrapper copies these from the decision it was given; it never writes, fabricates or chooses a decision itself.
- Production prerequisite: only provenance `official-market-ai:scope_restock_100a` counts, and its writer
  `AmendmentLedger.record_official_decision` is INERT (always `GuardUnavailable`, nothing recorded; a DB trigger
  `market_decisions_official_pending` also aborts any non-fixture insert). Until the owned integration in
  `NEXT_OWNED_INTEGRATION_BRIEF.md` is accepted, every production new-SKU admission is refused: the new tool CANNOT buy.
- Timing: admission requires TRUE elapsed spacing `created >= max(created over intents + amend_intents) + 1800 s`
  (not merely a later 30-minute UTC slot) and no clock regression, enforced by SQLite triggers on both routes.
- Official source author is still PENDING: no market-model generation has run for this scope and no candidate SKU,
  decision, inventory read or quote exists yet.
