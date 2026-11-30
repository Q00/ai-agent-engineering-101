# Round 4 - Afford Shop

Student: **26512073** ? Repository: `Tulga0419/ai-agent-engineering-101`

## Start and stop

Use PowerShell. The absolute path works from any folder:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\user\AgenticAI\ai-agent-engineering-101\submissions\26512073\round-4\start_round4.ps1" -ModelDesk
```

Enter the private market claim code in the terminal, never in chat or a tracked file. Keep the laptop awake, online and plugged in. Stop with **Ctrl+C**. Restart after changing Python files or `agent.json`; a running process does not reload them.

The launcher uses `.runtime/python312/python.exe` and the professor's model desk. The desk chooses its model; no personal OpenAI API key is needed in this mode. Both session model-call and token thresholds are currently disabled by user request. Usage remains logged.

For an offline import/configuration check, add `-Check`. Add `-Phone` only when a public mini-app tunnel is wanted. The local mini app uses port **8800**; the terminal prints the shop's current public tunnel URL.

## Current stocking and sales policy

The user authorized **up to 1,000,000 credits total** for an initial inventory basket before customer commitment. This is shared across products, categories and restarts. Start with **one unit per SKU** for variety; the existing wholesale tool caps a single purchase at 500,000 credits.

The agent chooses products from real catalog data and recent demand, checks grade/expiry/specification and costs, and uses existing forged wholesale tools. For the basket it calls `wholesale_quote` and `wholesale_buy` with `purpose: initial_stock`, without impersonating a customer inquiry. A saved quote is not inventory ownership.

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
& ./.runtime/python312/python.exe -m unittest discover -p 'test_*.py' -v
```

The last implementation check passed **101 offline tests**; see `logs/setup/initial-stock-tests-20261130T081757Z.txt`. Tests use scripted model/customer actions, mocked network/payment responses and ephemeral signing wallets. They do not prove live-model decisions or real market settlement. The stocking configuration was prepared with 0 spent and 1,000,000 remaining; consult the live ledger/logs for current amounts.

## Provenance and history

Course requirements are saved in `course_support/WEEK12_REQUIREMENTS.md`. `course_support/source.json` records the pinned upstream commit, original hashes and local changes. Local budget/bookkeeping and repair work is explicitly Codex-assisted; helper repair recipes were tested through the kit's forge flow. The market agent still chooses products and trading actions.

The original long setup document is preserved byte-for-byte in [the historical setup record](maintenance/history/SETUP-before-cleanup-20261130T082433Z.md). It documents previous limits, failed setups, attempts and diagnoses; historical settings are not necessarily current. Raw logs, old tool versions and Git history remain intact.
