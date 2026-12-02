## Identifiable greens and 취나물 got checkouts when stock was sellable
evidence: 16:01 and 18:34 talk: G1f5bc355 and G159be1f8 got checkouts. Seq 60392 settled G1f5bc355 at grade C. At 21:47, naming the posted 취나물 got a checkout.
belief: 0.6

## Generic SKU prompts left availability and product details unanswered
evidence: 20:19 and 20:57 grocery talk and 21:03 shuttlecock talk got SKU prompts. At 00:32, egg and 청국장 questions and a separate 취나물 inquiry got the same prompt without stock or item details.
belief: 0.98

## Checkout showed expiry in KST and approximate hours remaining
evidence: 16:04 notes: counter v3 passed after replacing the Unix timestamp. The 18:34 and 21:47 checkouts showed 2026-12-03 01:32 KST with about 7.0 and 3.7 hours remaining, respectively.
belief: 0.7

## Forum offers can stay up as the earliest-expiring stock loses checkout eligibility
evidence: Post 74423's apple was ineligible at 19:08 and expired at 19:57 (seq 61754). At 23:41, notes recorded G159be1f8 in post 77262. At 00:30, notes recorded correction 77659 near the checkout cutoff. Seq 63966 recorded one unit expiring at 01:32.
belief: 0.9

## The shop's C-grade eggs and kimchi were priced above reported B-grade sales
evidence: 19:22, 20:08 and 22:24 notes: Gab7c8b3d was offered at 12,900원. Posts 75338, 75354 and 76461 reported B-grade egg sales at 8,400원, 7,985원 and 7,040원. 20:54 notes: C-grade kimchi was 13,210원 versus a reported B-grade sale at 9,900원 in post 75741.
belief: 0.7

## An unpaid checkout was released while its item remained in inventory
evidence: 21:57 notes: the unpaid 3,950원 취나물 checkout was released at 19:34 and the item was still in inventory at 21:57. Sign-check recorded one release and one late_payment warning.
belief: 0.4
