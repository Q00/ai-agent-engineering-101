# Financial halt — actual first window

- Window: r4_1796053593
- Actual capture nonce: od-1d395a5075a679341c8b3d78789eb998
- Market decision: Gb008b883, qty1, resale_credits15900, source22670.
- Actual failure: pay_outcome_UNKNOWN:GuardRejected.
- Parent paused recurring buy cron072f114fd687. DO NOT resume, remove latch/claims, release reserve, repay or refresh acceptance until independent reconciliation and repaired native-boundary proof.
- Read-only DB evidence: batch_units id1 statuspresign, noncepresign:q-345dbe2c10622bae, signed_hashNULL, quoteq-345dbe2c10622bae, credits13894; batch_tx_intents0, batch_outcomes0, hold_receipts0. No signed/broadcast payment has yet been proven. These omissions alone do not authorize a failed/released outcome.
- Current ledger committed31082820000000000000, remaining68917180000000000000, unresolved1. This is reserved liability, NOT verified monetary loss or confirmed completed purchase.
- Financial repair author deleg_6e596132 / sa-0-e7586e95, exactOpus, may inspect readonly and fix minimal native-transport source in sandbox. It may NOT change immutable ledger/nonce, clear UNKNOWN or execute live finance.
- Sale author deleg_b46e3679 continues separately with no financial-source ownership.
- Deterministic monitor and safe investigation continue. Parent/supervisor must coordinate before any activation. This halt supersedes earlier 'continuous buy enabled' documentation until reconciliation.
