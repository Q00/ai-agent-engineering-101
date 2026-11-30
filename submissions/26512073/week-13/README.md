# Week 13 - payment, settlement and records

Student: **26512073**

The student confirmed that this homework is due before tomorrow's lecture
(December 1, 2026). The exact class start time has not been supplied.

## Required work

1. One complete trade log, in this order:
   - Negotiated agreement text.
   - Original `meshkit.transaction-contract/v1` wrapper.
   - Payment-routing decision and the mandate that produced it.
   - User, seller and platform ledger entries; combined balance must be 0.
   - `meshkit.transaction-event/v1` settlement event with the contract ID,
     contract hash and verified platform authentication tag.
2. A refund of that completed trade. Keep the original payment entries and add
   their opposites. Record the `refunded` state, combined balance 0, and checks
   that user and seller balances equal their values before the trade.
3. Publish the run/replay code, contract schema, mandate and honest process evidence.

Grading: complete trade 40%, reproducibility/verifiability 35%, refund 25%.
The required track uses mock payments. Live chain transfers are optional.

## Current status

- The lecturer-provided mock is copied to `course_support/mock_payment.py`.
- The student selected one lamp for 10,000 mock credits. `scenario.json` records
  the choice. `mandate.json` trusts Afford Shop with an automatic limit of 15,000.
- `check_routing.py` checks auto/confirmation/rejection using the provided gate;
  it is only a routing fixture, not a full negotiated or authenticated trade.
- `contract.py` and `contract.schema.json` now describe our student wrapper using
  the fields consumed by the official mock. No complete earlier official schema
  was found in the searched course sources; this is not labelled an official
  full schema. A team-provided earlier schema must be preserved if supplied.
- `agreement_draft.json` contains the proposed lamp terms, explicitly unaccepted.
- Four contract tests passed with simulated acceptance. They do not count as the
  required mini-app negotiation or settlement.
- The mini-app trade integration, append-only recorder, refund function and
  independent replay still need to be completed and run.
- No completed trade/refund is claimed. Round 4 market logs and its offline
  tests are not substitutes for these homework deliverables.

## Learning steps

1. Choose the product, price and payment mandate.
2. Reuse/confirm the course contract schema and show how an agreement becomes
   its unchanged `body`, `hash`, `auth_tags` wrapper.
3. Connect the mini-app agreement to the supplied routing and settlement code.
4. Append the authentic settlement event and verify its HMAC integrity tag.
5. Add and run the refund case, then independently replay the log.
6. Save failures and corrections in separate commits, verify the submission,
   and open the homework PR before class. Do not publish private keys/tokens.

The public demo HMAC key in the supplied mock is not an API key. HMAC proves
integrity/authentication to holders of that shared key; it is not a public-key
signature or proof of non-repudiation.

Source: [official Week 13 lecture and homework](https://github.com/Q00/ai-agent-engineering-101/blob/main/week-13-en.html).

## First check

From the repository folder:

```powershell
& submissions/26512073/round-4/.runtime/python312/python.exe submissions/26512073/week-13/check_routing.py
```

The lamp's 10,000 is under the 15,000 limit and its seller is trusted, so the
routing decision is `auto`. Above-limit and untrusted examples require
confirmation; a blocked seller is rejected. No settlement occurs in this check.
At the supplied 3% platform fee, the planned settlement entries will be user
-10,000, seller +9,700 and platform +300, summing to 0. We still need to execute
the full trade and append the actual refund before claiming either deliverable.

## Contract, in simple English

- `body` is the agreement: buyer, seller, one lamp and total 10,000 mock credits.
- `contract_id` lets later events refer to this particular agreement.
- `hash` is a SHA-256 fingerprint of the canonical body. Changing the price
  changes the fingerprint, so verification rejects an altered agreement.
- `auth_tags` contains buyer/seller HMAC tags using public lab-only fixture keys.
  This checks consistency within the demo, not real identity or non-repudiation.
- `seal(..., accepted=True)` is allowed only after the application records the
  buyer's acceptance. The boolean alone is not independent evidence of consent;
  the mini-app conversation must be logged alongside the contract.

The payment code must consume this wrapper without changing `body`. Settlement
and refund are separate events. The draft is not yet an accepted or paid trade.
