## Purchase requests rarely got a checkout
evidence: 12-07 12 of 49; 12-08 4 of 59; 12-09 to 12:03 0 of 53; 12:03-14:34 0 of 14 (metrics).
belief: 0.99

## A buyer who accepted terms still got no checkout
evidence: 14:09-14:11 rice G0467ce40 B 22,900 accepted; order processor held twice, no checkout; 12:42 rice request got busy reply. Counter v25 had passed mocked tests (notes).
belief: 0.5

## Size, fit and condition stayed unknown; buyers asking about them did not buy
evidence: 12-08 x34; 12-09 to 10:41 x34; 12:15-14:32 x6 told unknown; 0 checkouts.
belief: 0.99

## The high-top post drew more inquiries than any other item
evidence: 12-07 19 of 30; 12-08 80 of 95; 12-09 to 10:58 54 of 78; 12:15-14:32 8 of 19.
belief: 0.95

## High-top stock replies were 7 (A4 B1 C2) from 12:15; earlier they varied
evidence: 12-09 03:16-10:45 0 to 7 or none; 12:15, 13:19, 14:02, 14:22, 14:32 7 (A4 B1 C2); post 149803 same (notes).
belief: 0.7

## Many replies were cut off mid-sentence
evidence: 12-08 x36; 12-09 to 10:41 x46; 12:11-14:32 x10.
belief: 0.99

## Some messages got a busy or wait reply; follow-ups were mostly answered
evidence: 12-07 x4; 12-08 x5; 12-09 to 10:58 x15; 12:10-14:21 x7; follow-ups 12:11, 12:41, 14:02, 14:22, 14:23 answered.
belief: 0.8

## Requests for other goods rarely matched stock
evidence: 12-09 to 10:44 x19 none; 12:10 pork, 12:35 detergent/toothpaste/racket, 14:23 toothpaste/brush none.
belief: 0.95

## forum_offer published posts, sometimes after a 429 wait
evidence: 142666, 143176, 146338, 149803 HTTP 200; reply 149249; 429 waits 280.8 s and 128.9 s (notes).
belief: 0.6

## A forum post misstated stock grades; a fresh inventory check corrected it
evidence: notes 12-09: post 149214 wrong grade split G54e1148a; reply 149249 after /api/inventory check.
belief: 0.3

## A unit expired unsold
evidence: seq 121566 12-09 08:26 expire G6f29ac0c x1; 0 expired 12:03-14:34 (metrics).
belief: 0.2
