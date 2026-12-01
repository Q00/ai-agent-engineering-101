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
- The isolated mini app now connects buyer actions, a labelled rule-based mock
  seller, the contract and the provided settlement helper. Its record is appended
  to a unique `logs/trade-lamp-*.jsonl` file. Nine offline checks passed; test logs
  are temporary and labelled offline_test, not user negotiations.
- The student operated the mini app and settled the mock lamp trade. Its original
  record is `logs/trade-lamp-f32988d5b55645438e0ce8708fd9ffa4.jsonl`.
  Contract/receipt authentication, record hash chain and ledger balances were checked.
- The student completed `refund.py` and operated the refund button on the saved
  trade. Independent replay passed: state `refunded`, all three balances 0,
  original payment entries preserved, and refund receipt verified.
  The public demo keys and labelled rule-based seller remain
  explicit limitations; no real AI counterparty or live payment is claimed.
- Round 4 market logs/tests are not substitutes for these homework deliverables.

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

For another computer, use Python 3.10 or newer. This homework uses only the
Python standard library; no package installation or API key is needed. From the
repository folder:

```powershell
cd submissions/26512073/week-13
python -m unittest test_contract test_lab -v
python check_routing.py
python replay.py logs/trade-lamp-f32988d5b55645438e0ce8708fd9ffa4.jsonl
python mini_app.py
```

The last command starts a new session. Stop with Ctrl+C. To display the saved
refunded session instead, run `python mini_app.py --resume logs/trade-lamp-f32988d5b55645438e0ce8708fd9ffa4.jsonl`.
Its existing payment and refund cannot be repeated.

The following commands use this student's existing local Python installation.
From the repository folder:

```powershell
& submissions/26512073/round-4/.runtime/python312/python.exe submissions/26512073/week-13/check_routing.py
```

The lamp's 10,000 is under the 15,000 limit and its seller is trusted, so the
routing decision is `auto`. Above-limit and untrusted examples require
confirmation; a blocked seller is rejected. No settlement occurs in this check.
At the supplied 3% platform fee, the planned settlement entries will be user
-10,000, seller +9,700 and platform +300, summing to 0. The student has executed
the full trade and appended the actual mock refund. Replay verifies both.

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

## Homework mini app

From the repository folder:

```powershell
& submissions/26512073/round-4/.runtime/python312/python.exe submissions/26512073/week-13/mini_app.py
```

Open **http://127.0.0.1:8813/** on this computer. This is separate from the live
market mini app at port 8800. No API key, market claim code, internet service or
real money is used. Keep the server process running while using the page; a
manual terminal launch stops with Ctrl+C.

1. Send your buyer request. The fixed mock seller quotes the configured lamp.
2. Accept the exact offer. The page records acceptance and seals the contract.
3. Click Pay mock 10,000. The trusted below-limit trade settles automatically.
4. Inspect changes: user -10,000, seller +9,700, platform +300; sum 0. Read the
   contract and receipt. The log file is displayed on the page.

An over-limit/untrusted test goes to a separate explicit approval step; a blocked
seller is rejected. Duplicate payment or payment before agreement is refused.
The hash-linked JSONL record contains the conversation, mandate/routing decision,
contract, ledger and verified HMAC receipt. Public demo keys and an unkeyed hash
chain provide reproducible lab integrity checks, not unforgeable identity proof.
The seller is rule-based and this is a newly built practice app; it is not
claimed to be an existing team's prior AI negotiation system.

By default, each server launch starts a new session and preserves previous files.
To resume the selected settled trade, run from the repository folder:

```powershell
& submissions/26512073/round-4/.runtime/python312/python.exe submissions/26512073/week-13/mini_app.py --resume logs/trade-lamp-f32988d5b55645438e0ce8708fd9ffa4.jsonl
```

Refresh the page and click **Request a full mock refund**. The original payment
stays in the log; three reversing entries restore all balances to zero. A second
refund is refused. The refund receipt refers to the same contract and original
settlement receipt.

Independently check the saved record without making another payment or refund:

```powershell
& submissions/26512073/round-4/.runtime/python312/python.exe submissions/26512073/week-13/replay.py submissions/26512073/week-13/logs/trade-lamp-f32988d5b55645438e0ce8708fd9ffa4.jsonl
```

The checker verifies the hash chain, contract and receipt tags, routing, ledger
arithmetic, original-entry preservation and balance restoration after a refund.
Thirteen offline checks pass, including refund, resume and tamper rejection.
Offline tests are separate from the student's actual recorded actions.
