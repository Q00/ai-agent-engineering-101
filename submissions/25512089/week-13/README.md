# Week 13 — mock payment and settlement (provisional standalone demo)

Student submission workspace: `submissions/25512089/week-13/` (inferred from the course's general README, not separately specified in W13).

Source: [Week 13 lecture](https://wpti.dev/ai-agent-engineering-101/week-13-en.html), Q00, CC BY-NC-SA 4.0. Adapted teaching implementation; derivative code under CC BY-NC-SA 4.0. No real funds, chain calls, secrets or Round 4 files. Python standard library only (3.10+).

**Limitations:** no matching previous contract was found in the user's three local submission directories by the reported search. This creates a provisional contract schema using the fields explicitly named by W13 plus demo offer fields; compatibility with the instructor's actual W7/W11 wrapper is unverified. The mini app is a standalone localhost demo with deterministic buyer/seller negotiation, not a continuation of a verified team app or an LLM negotiation. Confirm whether this is acceptable before claiming the team deliverable is complete. HMAC uses a published demo key (not non-repudiation); logs are application-level append-only, not tamper-proof storage. Ledger balances represent changes from zero, not a bank balance. The demo uses the lecture's 3% fee, not the market's fee. Only single-process local testing is intended. No live chain bonus attempted.

## Run from this directory

```
python -m unittest discover -s tests -v
python run_demo.py
python verify_trade.py
python run_demo.py --budget 12000
```
At the last prompt enter `y` or `n` yourself; both outcomes can be verified. Default run automatically settles then refunds one trade. Logs append; preserve all attempts. If a process is interrupted mid-trade, replay will flag the incomplete sequence rather than silently remove it. Use a new `--log` path if you need a separate run, retain the old log.

Mini app: `python miniapp.py`, open http://127.0.0.1:8813, click Negotiate, Route & pay, Refund. Stop server with Ctrl+C, then `python verify_trade.py logs/miniapp_trade.jsonl`. Use the console run for the lecture's console confirmation checkpoint. Complete each negotiated trade before starting another. Browser confirmation is additionally implemented in the mini app.

## Evidence
- `logs/trade.jsonl` or `logs/miniapp_trade.jsonl`: agreement, wrapper, mandate, route, payment, settlement entries/balances, authenticated receipt and refund.
- `logs/recorder.jsonl` and `logs/miniapp_recorder.jsonl`: actual local attempts, elapsed seconds, outcome and human approvals. Console records a whole run; browser records each action, so report discard rates separately. Do not merge unlike units.
- `mandate.json`, `contract_schema.json`, all Python source, tests and local console output.
- `RECORDER_NOTES.md`: initial AI request and known decisions. Add actual rejected attempts, human modifications, timings and final results; don't invent evidence.

For the default 10,000 mock credit example, expected settlement user -10,000 / seller +9,700 / platform +300, sum 0; expected refund returns all three to zero. These are expected values until your own run produces logs.
