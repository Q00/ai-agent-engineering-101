# Week 13 — Payment, Settlement and Verifiable Ledger

Student ID: **25522018**  
Status: **self-contained synthetic mock demonstration (NOT a real A2A sale or Week 11 team-generated trade)**.

## What this package demonstrates

This package implements a provider-neutral mock flow modelled on the instructor's Week 13 lab:

1. Negotiation agreement text (clearly labelled synthetic).
2. A sealed `meshkit.transaction-contract/v1` wrapper (`body`, SHA-256 `hash`, buyer/seller *demo* HMAC `auth_tags`). The contract body is preserved unchanged once sealed.
3. Explicit payment routing policy (`auto_limit`, `trusted`, `blocked`), including rejection and an interactive human y/n confirmation function tested with injected responses.
4. Mock payment + three-account append-only settlement ledger (3% fee), zero-sum check.
5. `meshkit.transaction-event/v1` settlement receipt linked to the original contract ID/hash with platform HMAC.
6. Refund by three reversing entries, with the original three entries preserved and final balances returned to zero.
7. Independent verifier that reads only the JSONL trace and the published demo code/keys to check its hash chain, contract wrapper, routing, ledger moves, HMAC and transitions.

**No live wallet, real payment, market transaction or real customer exists in this demo.** This is not the user's Round 4 checkout/settlement system. Do not assert that it is a real team-mini-app end-to-end test.

## Reproduce (Python 3.10+, standard library only)

Run in this Week 13 folder:

```powershell
py -3 .\verify_trade.py .\logs\sample\trade.jsonl
py -3 -m unittest discover -s .\tests -v
py -3 .\demo_trade.py --output .\logs\my-local-run
py -3 .\verify_trade.py .\logs\my-local-run\trade.jsonl
```

`demo_trade.py` refuses to overwrite an existing run directory, preserving original evidence. It generates a **new** trace for each new output path. All timestamps in a newly generated run are UTC.

## Illustrative demo amounts (NOT Round 4 fees)

- Agreement: 1 practice stationery set, 4,200 **mock credits**.
- Week 13 lab fee rate: 3% = 126 credits.
- Settlement entries: user -4,200; seller +4,074; platform +126; sum 0.
- Refund entries: user +4,200; seller -4,074; platform -126; sum 0.
- Final balance of each account: 0.

**Important:** Week 13's 3% mock fee is intentionally distinct from the actual Round 4 clearing-house fee schedule.

## Demonstration limitations / what remains for a fully authentic submission

- The course expects a trace from the team's existing mini app and unchanged **original Week 7/11 canonical contract**. The repository worktree available here did not contain the student's Week 11 contract/negotiation artifacts. The sample contract is *illustrative*, and `contract_schema.json` is explicitly an illustrative subset — not a substitute for the team's original schema.
- To finish that requirement, replace **only the demo source adapter** in `make_demo_contract()` with the previously generated Week 11 wrapper and record a real mini-app negotiation with its provenance. Keep the original body byte-for-byte/canonically identical and keep the Week 13 event distinct. Rerun independent verification against that original wrapper and its real authentication setup.
- An interactive `authorize_route("confirm")` console prompt is implemented and tested with injected y/n answers, but the packaged sample is under the trusted-seller cap and so needs no actual human confirmation. For a genuine over-limit trade, call that function without a test double and record the human response in the audit trail.
- HMAC here uses *public demonstration keys*. It checks structure/integrity under those keys, not real identity or cryptographic non-repudiation.
- This code intentionally makes **zero network requests**. Optional Maroo testnet work is outside the required mock track.

## Grading evidence / process transparency

- `logs/sample/trade.jsonl`: standalone sample event stream.
- `logs/sample/verification.json`: verifier's verdict.
- `logs/test-results.txt`: unit-test output.
- `logs/PROCESS.md`: process notes, human intervention and rejected alternatives.
- `mock_payment.py`, `demo_trade.py`, `verify_trade.py`, `tests/`, `contract_schema.json`: published runnable code and explicit mandate.

Official lesson: https://wpti.dev/ai-agent-engineering-101/week-13-en.html

## Optional Week 07 local A2A negotiation replay (supplementary evidence)

The `week07_bridge.py` adapter uses **recorded local A2A test output** from the student's Week 07 buyer interacting with the **course kit's rule-based seller**. It reads a recorded agreement for one lamp at 120 credits (seller initially asked 130; task ID is copied from the log). The included excerpt was transcribed from the user's existing Week 07 local test log. The script can also ingest the original log file.

It constructs a **new Week 13 mock contract** derived from that local agreement, then independently exercises routing, mock payment, settlement, authentication tags, and refund using the existing Week 13 code. The output contains source excerpts and parsed agreement facts for replay. It does *not* modify the initial synthetic 4,200-credit sample.

This is not an original Week 11 signed canonical contract, a continuous live Week 13 mini-app run, real payment, or independent verification of the Week 07 Ed25519 seller signature. The Week 13 demo HMACs are made with public, simulation-only keys. Therefore **this supplements but does not fully satisfy the course requirement to use the actual Week 11 team's unmodified contract**.

```powershell
py -3 .\week07_bridge.py --source .\logs\week07-lamp\local_a2a_excerpt.txt --output .\logs\week07-lamp\my-local-run
py -3 .\verify_trade.py .\logs\week07-lamp\my-local-run\trade.jsonl
py -3 -m unittest discover -s .\tests -v
```

Or provide the unmodified original local source log:

```powershell
py -3 .\week07_bridge.py --source "D:\ai-agent-engineering-101-q00\submissions\25522018\week-07\logs\buyer-under-test-buyer_deal-1.log" --output .\logs\week07-lamp\full-local-replay
py -3 .\verify_trade.py .\logs\week07-lamp\full-local-replay\trade.jsonl
```

Existing evidence is never overwritten; choose a fresh output directory. Never commit private keys.
