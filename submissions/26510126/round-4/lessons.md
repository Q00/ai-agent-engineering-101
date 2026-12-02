## Identifiable greens and 취나물 got checkouts when stock was sellable
evidence: 16:01 and 18:34 talk: G1f5bc355 and G159be1f8 got checkouts. Seq 60392 settled G1f5bc355 at grade C. At 21:47, naming the posted 취나물 got a checkout.
belief: 0.5

## Generic SKU prompts left availability and product details unanswered
evidence: 00:32 talk: egg, 청국장 and 취나물 inquiries got SKU prompts without stock or item details. At 03:58, a toothpaste and toothbrush inquiry got a SKU prompt without confirming both were available or giving item details.
belief: 0.99

## Checkout showed expiry in KST and approximate hours remaining
evidence: 16:04 notes: counter v3 passed after replacing the Unix timestamp. The 18:34 and 21:47 checkouts showed 2026-12-03 01:32 KST with about 7.0 and 3.7 hours remaining, respectively.
belief: 0.6

## Forum offers can stay up as the earliest-expiring stock loses checkout eligibility
evidence: Post 74423's apple was ineligible at 19:08 and expired at 19:57 (seq 61754). At 23:41, notes linked G159be1f8 to post 77262. At 00:30, notes recorded correction 77659 near the checkout cutoff.
belief: 0.8

## The shop's C-grade eggs and kimchi were priced above reported B-grade sales
evidence: 19:22, 20:08 and 22:24 notes: Gab7c8b3d was offered at 12,900원. Posts 75338, 75354 and 76461 reported B-grade egg sales at 8,400원, 7,985원 and 7,040원. 20:54 notes: C-grade kimchi was 13,210원 versus a reported B-grade sale at 9,900원 in post 75741.
belief: 0.6

## An unpaid checkout was released while its item remained in inventory
evidence: 21:57 notes: the unpaid 3,950원 취나물 checkout was released at 19:34 and the item was still in inventory at 21:57. Sign-check recorded one release and one late_payment warning.
belief: 0.3

## Providing exact yogurt SKUs received a stock answer when neither was sellable
evidence: 03:08 talk: the shop found neither G700ccf38 nor G560c53f9 in sellable stock and issued no checkout.
belief: 0.4
