# Maintenance after the checkout v5 repair

Checkout v5 was repaired by the Codex coding assistant through Toolbox.forge, not authored by the market model. The full candidate, failed first test, successful tests and authorship are in logs/setup/codex-checkout-repair-*.json. Do not describe it as an autonomous model-generated repair.

The independent mocked checkout gate now passes. Own tests also verify an ephemeral signature, two preserved unit holds, duplicate rejection, malformed inputs, actual expiry/customer shelf life, the exact 50% total-cost loss boundary, corrupted state and failed persistence. Do not repeatedly rebuild this checkout without a concrete failing case.

The recorded risk assessment is the agent's judgment; the tool checks its unit/expiry identity and records it. It is not an external proof of future demand or a universal expiry threshold. Keep the user's strategy and refuse unsupported loss claims.

Four historical issuances were imported conservatively into business_holds_v2.json from preserved signed results. Three are unresolved; one has saved evidence of settlement. This is NOT a new live reconciliation. Do not release uncertain units, ask for duplicate payments, or infer nonpayment from recent/truncated ledger results. The old holds.json/reconciliation.json test fixtures remain unchanged and are not business evidence.

Remaining validation: read actual inventory, current fee/clearing contracts and complete relevant ledger/chain records using read-only tools. Verify real payments and settlements with exact identities and amounts. The existing reconciliation helper's caller-supplied complete_coverage is not proof of full coverage. Report its limits honestly; do not call real trading actions in repair-only mode.

Use read_tool for current or archived source, @checkout_contract for acceptance tests, and write_note for reports. No inspection/report helper is needed. Never claim a live sale or reconciliation from a passing mock test. Keep session limits, preserve failure evidence and end with a short English status.
