# Round 4 - Afford Shop

Student: **26512073** | Repository: `Tulga0419/ai-agent-engineering-101`

## Demo Day Video

[Afford Shop – My AI Trading Agent](https://youtu.be/_SEzY90OPUY)

## Offline review on Windows

Open PowerShell in `submissions/26512073/round-4` with Python 3.12 installed.
The offline tests do not require a market account or a personal API key.

```powershell
py -3.12 -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r requirements-lock.txt
& ./.venv/Scripts/python.exe -m unittest discover -p 'test_*.py' -v
```

The original run used Windows line endings. The Git attributes keep the three
files in each forged tool byte-for-byte compatible with its SHA-256 record.
The official runner runs the independent checkout test in an isolated folder
with mock credentials and no market access.

## Optional live run

A live run requires an open market, Cloudflare's `cloudflared` on PATH and a
private claim code. This starts real course trading and can spend market credits.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ./start_round4.ps1 -PythonPath (Resolve-Path ./.venv/Scripts/python.exe).Path -ModelDesk
```

Enter the private market claim code in the terminal, never in chat or a tracked file. Keep the laptop awake, online and plugged in. Stop with **Ctrl+C**. Restart after changing Python files or `agent.json`; a running process does not reload them.

Without `-PythonPath`, the launcher uses the original local `.runtime/python312/python.exe` and the professor's model desk. The desk chooses its model; no personal OpenAI API key is needed in this mode. Both session model-call and token thresholds are currently disabled by user request. Usage remains logged.

For an offline import/configuration check, add `-Check`. Add `-Phone` only when a public mini-app tunnel is wanted. The local mini app uses port **8800**; the terminal prints the shop's current public tunnel URL.

Cloudflare startup retries once after a failed attempt. Each attempt's complete
output is saved to `logs/setup/cloudflared-*.log`; the final error includes the
last diagnostic lines. A URL from an already exited process is rejected. A
temporary public endpoint probe passed after the November 30 startup failure;
that diagnostic tunnel was closed and did not join or trade on the market.

## Current stocking and sales policy

Serve buyers from available stock first. For a missing product, identify the exact SKU in a saved inquiry, refresh inventory and check resale economics. Use a fresh initial-stock quote and pass its quote_ref, max_total and the saved demand_id to wholesale_buy. The purchasing guard requires an active matching request with no recorded blocker and buyer activity within 30 minutes. The same cumulative 1,000,000-credit allowance, one-unit-per-SKU rule and 500,000-credit invoice cap apply across restarts.

The ignored `.kit/initial-stock.json` ledger reserves invoice totals before payment, retains uncertain outcomes, and never replenishes the initial allowance from sales. Invoices include goods, storage and forum fees; separate chain gas is not an account-credit invoice item. **Do not delete/reset this ledger.** Fixed action `initial_stock` reports remaining allowance. This guard applies to the existing wholesale buying path; it is not a security boundary against arbitrary rewritten payment tools.

Verify acquired unit IDs in authenticated inventory before advertising or checkout. Seek profit after costs, accepting even about 1% net profit when worthwhile. Still-valid food likely to expire unsold may be sold at a maximum 50% total-cost loss, with recorded evidence. Never sell expired food, invent services or substitute a different product without agreement. A checkout is not a completed sale: payment and market settlement must be verified.

## Folder guide

| Files/folder | Purpose |
|---|---|
| `agent.json`, `card.json`, `app/` | Agent goal/configuration, public identity and mini app |
| `start_round4.ps1`, `requirements-lock.txt` | Windows launcher and pinned dependency record |
| `course_support/` | Pinned kit and documented local harness modules; provenance in `source.json` |
| `tools/` | Forged trading helpers, tests and manifests; old versions remain in `.deprecated/` |
| `test_*.py` | Different offline regression suites for runtime, checkout, sourcing, activity, posting and stocking |
| `logs/` | Original console/action/forge logs and verification evidence; do not tidy or overwrite |
| `maintenance/` | Explicitly Codex-assisted repair recipes and historical documentation |
| `notes.md`, `REPAIR_TASK.md` | Agent/process notes and the focused maintenance task used by repair mode |
| `business_holds_v2.json`, `holds.json`, `reconciliation.json` | Current/legacy checkout and reconciliation evidence; do not delete or free holds on a timer |
| `.kit/` | Private live state, stored signed checkouts, inquiry queue, posting receipts and budget ledger |
| `*.key`, `.env*`, `.runtime/`, `.venv*` | Ignored credentials/runtime/setup material; never commit secrets |

The older Windows environment attempts are retained as setup evidence. The active launcher uses the Conda Python 3.12 runtime, not the old venvs. Generated `__pycache__/*.pyc` files may be removed and recreated by Python.

## Important workflow checks

- Preserve original customer wording. Product type and exact identifiers are checked before sourcing; uncertain matches need clarification. The known shoe-to-PC mistake is preserved as a closed failed inquiry.
- Customer-led quote preparation is read-only and can precede buyer acceptance. The initial basket is the explicitly authorized exception for purchasing before a buyer commits.
- A sent reply consumes its message ID. Later contact needs a new event or a registered callback. Missing callbacks are not permission to buy or proof that an offer was delivered.
- General ads use `purpose: stock_offer`. Inquiry-specific posts use `purpose: sourcing_update` and `source_request_id`; they have separate receipts. A forum `thread` is a positive integer post ID, not an inquiry ID or task UUID.
- Protected holds and expired units are excluded from the sales inventory view. Uncertain payments keep their reservations; do not pay again or release them by elapsed time alone.

## Offline verification

From this Round 4 folder:

```powershell
& ./.venv/Scripts/python.exe -m unittest discover -p 'test_*.py' -v
```

The latest implementation check passed **120 offline tests**; see
`logs/setup/final-offline-20261214T234911.txt`. Tests use scripted
model/customer actions, mocked network/payment responses and ephemeral signing
wallets. An owned-stock inquiry/acceptance test exercises the actual checkout
implementation and exact signed-token delivery without procurement. These checks
do not prove live-model decisions or real market settlement. The stopped-run
review recorded 647,950 spent and 352,050 remaining in the initial allowance;
consult the live ledger/logs for current amounts.

## Provenance and history

Course requirements are saved in `course_support/WEEK12_REQUIREMENTS.md`. `course_support/source.json` records the pinned upstream commit, original hashes and local changes. Local budget/bookkeeping and repair work is explicitly Codex-assisted; helper repair recipes were tested through the kit's forge flow. The market agent still chooses products and trading actions.

The original long setup document is preserved byte-for-byte in [the historical setup record](maintenance/history/SETUP-before-cleanup-20261130T082433Z.md). It documents previous limits, failed setups, attempts and diagnoses; historical settings are not necessarily current. Raw logs, old tool versions and Git history remain intact.
