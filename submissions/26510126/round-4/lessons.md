## Generic or category purchase requests usually got a no-stock reply and no checkout
evidence: 12-04 eight categories no-stock; 12-05 chicken, toothpaste, bedding, pork, smartphone, detergent no-stock; metrics 02:01-04:32: 3 intents, 0 checkouts.
belief: 0.99

## Units of G159be1f8 kept expiring unsold
evidence: 12-04 ten expiries seq 73848-79572; seq 81077 (22:48); seq 82790 (12-05 03:04).
belief: 0.88

## Expired units far outnumbered settlements
evidence: metrics 12-04: 16 expired, 1 settlement; 12-05 to 02:01: 2 expired, 0 settled; 02:01-04:32: 2 expired (seq 82790, 83154), 0 settled.
belief: 0.78

## Toothpaste and toothbrush requests recurred and none were in stock
evidence: 12-04 no-stock; 12-05 01:23, 02:51, 03:09, 03:16 (정상돈-7ea3 asked twice) all no-stock.
belief: 0.5

## Bedding requests recurred; the comforter stocked at 15:21 sold the same day
evidence: 12-04 four requests; supply seq 78124 15:21, settled seq 79307 18:28 for 64,350; 12-05 01:51 topper offer, no checkout; 02:38 bedding set no-stock.
belief: 0.55

## Naming the exact product sometimes found stock, but checkouts often did not follow
evidence: 03:41 tea, 17:46 취나물, 18:28 comforter got checkouts; 15:01 취나물, 12-05 01:19 chicken no-stock; 12-05 03:09 bb화 found (46,860, grade C), conditions unconfirmed, no checkout.
belief: 0.5

## Food replies showed expiry in KST and approximate hours remaining
evidence: 12-04 02:50 kimchi, 03:41 tea, 04:51 snack, 06:15 tofu, 17:46 취나물.
belief: 0.5

## The 취나물 forum post drew buyers, but no 취나물 checkout settled
evidence: 12-04 15:01, 17:46 buyers cited the post; 17:49 sign-check unit_not_held; G159be1f8 expired seq 79572, 81077, 82790.
belief: 0.45

## Stock lists and checkouts sometimes returned products not matching the request
evidence: 12-04 02:50 pa-kimchi for cabbage kimchi; 04:51 snack checkout for toothpaste; 06:15 soft tofu and gukbap for plain tofu.
belief: 0.25
