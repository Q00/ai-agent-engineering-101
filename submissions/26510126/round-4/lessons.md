## Generic or category purchase requests usually got a no-stock reply and no checkout
evidence: 12-04 toothpaste, bedding, vegetables, chicken/beer, LED, eggs, yogurt, sneakers all no-stock; 12-05 01:19 chicken 1.1kg, 01:23 toothpaste/toothbrush no-stock; metrics to 12-05 02:01: 2 intents, 0 checkouts.
belief: 0.99

## Units of G159be1f8 kept expiring unsold
evidence: 12-04 ten expiries seq 73848 to 79572; another at seq 81077 (22:48).
belief: 0.83

## The 취나물 forum post drew buyers, but no 취나물 checkout settled
evidence: 15:01 and 17:46 buyers cited the post; 17:46 checkout did not settle (sign-check 17:49 unit_not_held); G159be1f8 units expired at seq 79572 and 81077.
belief: 0.55

## Expired units far outnumbered settlements
evidence: metrics 12-04: 16 expired, 1 settlement; 21:00-23:31: 1 expired, 0 settlements; 23:31-02:01: 1 expired (seq 82087 Gb5f1ef48), 0 settlements.
belief: 0.7

## Food replies showed expiry in KST and approximate hours remaining
evidence: 02:50 kimchi, 03:41 tea, 04:51 snack, 06:15 tofu, 17:46 취나물.
belief: 0.6

## Naming the exact product and SKU sometimes led to a checkout, but often still got no-stock
evidence: 03:41 tea, 17:46 취나물 G159be1f8, 18:28 comforter G16dda9bb got checkouts; 15:01 취나물 and 12-05 01:19 chicken Gafd47283 with name and SKU got no-stock.
belief: 0.45

## Stock lists and checkouts sometimes returned products not matching the request
evidence: 02:50 cabbage kimchi request got pa-kimchi list; 04:51 toothpaste request got a snack checkout; 06:15 plain tofu got soft tofu and gukbap.
belief: 0.35

## Bedding requests recurred, and the comforter stocked at 15:21 sold the same day
evidence: 12-04 09:00, 13:41, 14:11, 18:27 requests; supply seq 78124 15:21, settled seq 79307 18:28 for 64,350; 12-05 01:51 bedding request got a topper offer at 29,900, no checkout.
belief: 0.5
