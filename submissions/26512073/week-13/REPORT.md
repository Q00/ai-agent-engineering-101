# Week 13 report

Student: 26512073

I chose one lamp for 10,000 mock credits. I used the local mini app to ask for
the price, accept the offer, pay and request a full refund.

The payment gave the buyer -10,000, the seller +9,700 and the platform +300.
My refund function added the opposite amounts. All three balances returned to
0. The original payment stayed in the log.

The saved record contains the conversation, contract, payment decision, ledger
and receipts. Independent replay passed, and 13 offline tests passed.

I asked Codex to help connect the page, check my refund code and verify the
record. I chose the lamp and operated the page myself. We first tested routing
and contracts separately; those tests were not complete trades. We later added
resume support so the refund used the same saved trade instead of a new one.
The test logs and separate commits preserve this process.

This is a local practice app with a rule-based seller, not an existing team AI
mini app. The contract schema is a student version compatible with the supplied
mock. Public demo HMAC keys check the demo record; they do not prove real
identity. No real payment or API key was used. The team-app requirement still
needs confirmation before this is claimed as a complete course submission.

Run and replay commands are in [README.md](README.md). The recorded trade is
[the lamp log](logs/trade-lamp-f32988d5b55645438e0ce8708fd9ffa4.jsonl).
