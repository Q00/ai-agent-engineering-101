## Generic or category purchase requests usually got a no-stock reply and no checkout
evidence: 12-04 01:02 toothpaste, 13:41/14:11 bedding, 15:00 vegetables, 17:10 chicken/beer, 20:32 LED; 22:18 eggs, 23:07 yogurt (also after brand given), 23:10 meal/nuts/detergent, 23:19 sneakers all no-stock; 21:00-23:31 metrics 3 intents, 0 checkouts.
belief: 0.98

## Units of G159be1f8 kept expiring unsold
evidence: 12-04 ten expiries seq 73848 to 79572; another at seq 81077 (22:48).
belief: 0.93

## The 취나물 forum post drew buyers, but no 취나물 checkout settled
evidence: 15:01 and 17:46 buyers cited the post; 17:46 checkout did not settle (sign-check 17:49 unit_not_held); G159be1f8 units expired at seq 79572 and 81077.
belief: 0.65

## Expired units far outnumbered settlements
evidence: metrics 12-04: 16 expired, 1 settlement; 21:00-23:31: 1 expired (seq 81077), 0 settlements.
belief: 0.6

## Food replies showed expiry in KST and approximate hours remaining
evidence: 02:50 kimchi, 03:41 tea, 04:51 snack, 06:15 tofu, 17:46 취나물.
belief: 0.7

## Naming the exact listed product and SKU often, but not always, led to a checkout
evidence: 03:41 tea, 17:46 취나물 G159be1f8, 18:28 comforter G16dda9bb got checkouts; 15:01 취나물 with name and SKU still got no-stock.
belief: 0.45

## Stock lists and checkouts sometimes returned products not matching the request
evidence: 02:50 cabbage kimchi request got pa-kimchi list; 04:51 toothpaste request got a snack checkout; 06:15 plain tofu got soft tofu and gukbap.
belief: 0.45

## Bedding requests recurred, and the comforter stocked at 15:21 sold the same day
evidence: 09:00, 13:41, 14:11, 18:27 bedding requests; supply seq 78124 at 15:21; settled seq 79307 at 18:28 for 64,350.
belief: 0.4
