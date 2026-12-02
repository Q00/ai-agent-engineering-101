## A SKU-specific checkout converted a buyer who asked about expiry and checkout grade
evidence: 16:01 talk: G1f5bc355 buyer asked about expiry and C grade. The shop sent checkout, and ledger seq 60392 settled at 9,900 credits with grade and claim both C.
belief: 0.6

## Generic inventory replies left specific purchase requests unanswered
evidence: 16:00 and 17:38 talk: the shop asked for a SKU or name despite a named chive product and, later, apple SKU G13e9d565. Neither reply addressed availability or sent checkout.
belief: 0.6

## KST expiry times and approximate hours remaining passed the counter test
evidence: 16:04 notes: a customer saw expiry as Unix epoch. Counter v3 was updated to show KST time and approximate hours remaining, and the test passed.
belief: 0.5

## Forum offers can conflict with counter eligibility and list price
evidence: 16:10 and 16:21 notes: post 73734 offered expiring chives for 5,000 credits. forum_offer v3 was aligned with the counter's 3,700-second cutoff and list price. A 429 delayed the correction, which appeared as post 73812.
belief: 0.6
