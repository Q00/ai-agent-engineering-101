# Week 13 Report

Student ID: 25512089

## Objective

Demonstrate negotiation, contract authentication,
payment routing, settlement, receipts and refunds
using a local mock payment layer.

## Deliverable 1: End-to-End Trade

The 10,000-credit demonstration completed successfully.

| Account | Settlement |
|---|---:|
| User | -10000 |
| Seller | 9700 |
| Platform | 300 |
| Total | 0 |

The independent verifier passed the trade records.

## Deliverable 2: Refund

All three account balances returned to zero.
Original ledger entries were preserved.

## Human Confirmation

A 12,000-credit payment exceeded the automatic limit.
The user entered y to approve the payment.

Settlement: user -12000, seller 11640, platform 360.
After refund: all balances returned to zero.

## Verification

- Automated tests passed.
- Console trade replay passed.
- Mini app trade replay passed.
- Authentication and zero-sum checks passed.

## Recorder Results

### Console runs

- Recorded attempts: 2
- Discard rate: 0/2
- Iteration seconds: [0.011, 11.43]
- Human interventions: [{"ts": 1795759387.6803827, "reason": "routing requires confirmation", "approved": true, "input": "y"}]

### Mini app actions

- Recorded attempts: 6
- Discard rate: 0/6
- Iteration seconds: [0.006, 0.003, 0.002, 0.002, 0.003, 0.001]
- Human interventions: []

Console attempts and browser actions are different
measurement units and are reported separately.

## Limitations

This is a standalone local mock payment demonstration.
No matching prior contract was found in the searched
submission files. The contract schema is provisional,
and negotiation uses deterministic demo agents.

Compatibility with the original team mini app has
not been established. No real money or blockchain
payment was used.

## Reference

https://wpti.dev/ai-agent-engineering-101/week-13-en.html

## Final replay verification update

- Automated tests: 20/20 passed.
- Agreement text and negotiation sequence verified.
- Console and mini app transaction logs passed replay.
- Original transaction records preserved.

## Round 4 Mini App Integration

- Added a Week 13 mock payment interface to the existing Round 4 mini app.
- Automated tests: 20/20 passed.
- Mini app transaction replay: 5/5 passed.
- Console transaction replay: 2/2 passed.
- Settlement, authentication and refund verified.
- Mock payments remain isolated from live trading and Maroo wallets.
- Compatibility with the original course contract remains unconfirmed.

