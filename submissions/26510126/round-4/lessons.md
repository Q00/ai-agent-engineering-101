## Identifiable greens and 취나물 got checkouts when stock was sellable
evidence: 16:01 and 18:34 talk: G1f5bc355 and G159be1f8 got checkouts. Ledger seq 60392 settled G1f5bc355 at grade C, as claimed. At 21:47, naming the posted 취나물 got a checkout. At 22:11, neither exact yogurt SKU was found in sellable stock.
belief: 0.7

## Generic SKU prompts left availability and product details unanswered
evidence: 16:00 and 17:38 talk: chives and apple G13e9d565 got generic replies. At 19:14, dental supplies availability stayed unclear. At 20:19 and 20:57, grocery requests got SKU prompts. At 21:03, a shuttlecock inquiry got a SKU prompt with no stock confirmation, quantity, grade or price.
belief: 0.95

## Checkout showed expiry in KST and approximate hours remaining
evidence: 16:04 notes: counter v3 passed after replacing the Unix timestamp. The 18:34 and 21:47 checkouts showed 2026-12-03 01:32 KST with about 7.0 and 3.7 hours remaining, respectively.
belief: 0.8

## Forum offers can stay up after checkout eligibility ends
evidence: 16:10 and 16:21 notes: chive offer 73734 was corrected in post 73812. Post 74423's apple was ineligible at 19:08 and expired at 19:57 (seq 61754). 22:24 and 23:02 notes: checkout excluded Gee21123c before expiry (seq 62773). After a 429 at 22:42, the correction appeared in post 76946 at 23:02.
belief: 0.85

## The shop's C-grade eggs and kimchi were priced above reported B-grade sales
evidence: 19:22, 20:08 and 22:24 notes: Gab7c8b3d was offered at 12,900원 in post 75169. Posts 75338, 75354 and 76461 reported B-grade egg sales at 8,400원, 7,985원 and 7,040원. 20:54 notes: C-grade kimchi was 13,210원 versus a reported B-grade sale at 9,900원 in post 75741.
belief: 0.8

## An unpaid checkout was released while its item remained in inventory
evidence: 21:57 notes: the unpaid 3,950원 취나물 checkout was released at 19:34 and the item was still in inventory at 21:57. Sign-check recorded one release and one late_payment warning.
belief: 0.5
