# Process and provenance notes

**Prepared:** 2026-12-01 (example design). Student: 25522018.

## Source and scope
- The instructor's Week 13 lesson specifies a 3% in-memory settlement ledger, the 3-way mandate routing gate, `meshkit.transaction-event/v1`, HMAC authenticated receipt, append-only refund, and independent replay.
- The user supplied a separate Round 4 agent mock integration report, but that uses the Round 4 JWT/settlement protocol rather than the Week 13 classroom transaction-contract schema. It was not transplanted or represented as Week 13 output.
- No local Week 11 team mini-app negotiation or original canonical contract was available to this generation process. The trade is deliberately labelled *synthetic*.

## Iteration / discard / human intervention
- Baseline: one implemented demonstration with 1 synthetic trade and 1 simulated refund.
- Rejected design: asserting the Round 4 sandbox test counts as the Week 13 team-mini-app trade; the schemas and evidence requirements are different.
- Rejected design: inventing a live chain tx hash or real human approval to make the exercise appear completed; unnecessary and misleading.
- Human intervention: user confirmed Git worktree setup; no real payment or demo confirmation was requested in the generated sample. The trade is auto-routed via an explicit mandate.
- Discard rate: **0/1 executed demonstration runs discarded** in the packaged evidence. Unit-test invalid inputs are expected rejection cases, not discarded production iterations.
- Time to verdict: reproducible with `python -m unittest` and `verify_trade.py`; see generated verification log. Original development timing was not measured, and no number is invented.

## Known gaps
- Replace example negotiation and contract with actual Week 11/team-mini-app evidence before asserting full course lab completion.
- Confirmation routing is tested, but no interactive human decision is recorded in the synthetic auto-approved sample.
- HMAC uses public demonstration keys and does not establish third-party attribution or non-repudiation.

## Supplemental replay from earlier local Week 07 A2A evidence (2026-12-01)
- Input selected: observed Week 07 kit-seller negotiation of 1 lamp for 120 credits, source task ID preserved.
- Implementation: `week07_bridge.py` parses and validates agreement data; constructs a NEW Week 13 demo contract (not falsely called the original Week 11 contract); uses unchanged mock routing, ledger, and receipt functions.
- Tested: original 11 tests plus four supplemental tests = 15 passing locally in assistant's validation environment. A separately generated 12-event replay log passed `verify_trade.py`. User must rerun locally before pushing.
- Rejected approach: copying the Week 07 `sig_seller` into the new HMAC or claiming that it was cryptographically verified. We have no validated public key or original Week 11 contract, so that would overstate evidence.
- No human approval was simulated or claimed for this under-limit trusted demo; no live payment or transfer occurred.
