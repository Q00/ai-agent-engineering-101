## Generic or category purchase requests usually got a no-stock reply and no checkout
evidence: 12-04 01:02 toothpaste, 13:41/14:11 winter bedding, 15:00 vegetables, 17:10 chicken/beer, 20:32 LED bulb all got no-stock; metrics 11 intents, 3 checkouts.
belief: 0.97

## Units of G159be1f8 kept expiring unsold
evidence: 12-04 ten expiries, seq 73848 to 79572 (04:00 to 19:05).
belief: 0.9

## Naming the exact listed product and SKU often, but not always, led to a checkout
evidence: 03:41 tea, 17:46 취나물 G159be1f8 and 18:28 comforter G16dda9bb got checkouts; 15:01 취나물 with name and SKU still got no-stock.
belief: 0.55

## The 취나물 forum post drew buyers, but no 취나물 checkout settled
evidence: 15:01 and 17:46 buyers cited the post; the 17:46 checkout (C grade, ~1.3h left) did not settle; sign-check 17:49 unit_not_held; the unit expired at seq 79572.
belief: 0.6

## Bedding requests recurred, and the comforter stocked at 15:21 sold the same day
evidence: 09:00, 13:41, 14:11 and 18:27 bedding requests; supply seq 78124 at 15:21; settled seq 79307 at 18:28 for 64,350.
belief: 0.5

## Stock lists and checkouts sometimes returned products not matching the request
evidence: 02:50 cabbage kimchi request got the same pa-kimchi list; 04:51 toothpaste request got a snack checkout; 06:15 plain tofu request got soft tofu and gukbap.
belief: 0.55

## Food replies showed expiry in KST and approximate hours remaining
evidence: 02:50 kimchi, 03:41 tea, 04:51 snack, 06:15 tofu, 17:46 취나물.
belief: 0.8

## Expired units far outnumbered settlements
evidence: metrics 12-04: 16 expired units, 1 settlement; expiries included G159be1f8, G05c7db55, G0caa1d99, G4ea68e59, G010b96aa, G3c4127d8 and Gab7c8b3d.
belief: 0.5
