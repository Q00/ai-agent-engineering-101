# Week 07 local A2A negotiation replay provenance

Source: student-provided Week 07 `buyer-under-test-buyer_deal-1.log` extract, from an automated local course-kit buyer/deal test. The included `local_a2a_excerpt.txt` contains relevant lines exactly as provided in the chat; the full original local log is held by the student.

Observed facts: `Kit Shop` asked 130 credits for a lamp, the buyer offered 120 credits within a 120-credit budget, and the A2A task `55f5d015-9708-49e0-ae8a-5f6c678d77f2` ended in `TASK_STATE_COMPLETED`. The returned signed-receipt **text** included lamp, 120.0, that task ID and a `sig_seller` field. This package does **not** authenticate that Ed25519 signature or prove real delivery.

Week 13 bridge then created a **new** mock canonical contract from the observed terms, and a demo HMAC/ledger/settlement/refund trace. It is neither the unchanged Week 11 original contract nor a complete live mini-app payment integration. The full original Week 07 signature key is not included, and no private key should be included in this submission.

Mock amounts: total 120 credits; lab 3% fee rounded to 4; user -120, seller +116, platform +4; refund reverses each entry; net balances zero. This is distinct from the Round 4 live market fee formula.
