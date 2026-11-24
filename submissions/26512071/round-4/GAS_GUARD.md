# GAS_GUARD — owned-runtime signing guard for one shop supply payment

Status: **installed in the runtime, ready for activation, not activated.** The guard is live whenever the runtime is
started via `launch_round4.py` → `market_runtime.run_official`. As of this commit, the generated tool
`tools/safe_supply_one` (v2) still fails closed on `execute=true`, so nothing can pay until the parent activates it (see
below). This change did not touch any generated tool file or official `scripts/round4` file.

## What it does

- `gas_budget_guard.guarded_signer(kit.Signer)` returns a **subclass of the official kit Signer**. `sign` and `sign_jwt`
  go straight to the official `Signer.do`, unchanged. `grant`/`revoke` are inherited as-is.
- When `pay` comes from tool `safe_supply_one` with role `shop`, it runs the **official** `Signer.do` (pay_limit check, then
  `maroo.pay` for estimate, nonce, sign, broadcast and receipt, plus the `sent` record) with a scoped `keys` mapping. That
  mapping holds only a proxy shop wallet. Its `account.sign_transaction` is the guard. The proxy wallet exposes no key.
  `maroo` globals, `maroo.Wallet`, the shared key objects and the buyer key are not modified.
- Any other pay (another tool, the buyer role, or another wallet) raises `GuardRejected` before any RPC call. Sandbox test pays
  (`testing`) still get the official zero hash, and the guard consumes nothing for them.
- Mandate authority: `kit.pay` cannot carry a mandate id. The binding of tool `safe_supply_one` + role `shop` therefore
  serves as the mandate `sales-one-unit-20261124-v1`, hardcoded in `gas_budget_guard.py`. The quantity of one is still
  enforced by the generated tool's own validation.

## Exact signing check (before the key is touched)

- The payload must be exactly `{chainId, nonce, to, value, data, gas, gasPrice}` (legacy) or
  `{chainId, nonce, to, value, data, gas, maxFeePerGas, maxPriorityFeePerGas}` (EIP-1559). Mixed sets, unknown sets,
  `type`, `accessList` and `from` are rejected.
- Every number must be a Python `int`. Bools, floats, strings and negative values are rejected, and `gas` must be ≥ 1. `chainId` must be
  450815, `to` must be a 0x address, `data` must be bytes or hex, and the priority fee must be ≤ the max fee.
- **The cap includes gas:** `value + gas × (gasPrice | maxFeePerGas) ≤ 20 × 10**18 wei`. `gas` here is the limit that maroo.pay
  already padded (`estimate × 12 // 10`), so the cap covers the worst case and no gas override is needed.
- The payload must match the kit.pay request (`to`, `wei`, `data`).
- The guard signs a frozen copy (a `TxIntent` dataclass). It builds a fresh dict for the account, so the caller cannot
  change the transaction after validation.

## Denomination

`maroo.CREDIT_WEI = 10**15`, so 1,000 credits = 1 tOKRW = 10**18 wei. The cap is 20 tOKRW = 20,000 credits =
`20 * 10**18` wei. It is hardcoded in wei and does not depend on the `MAROO_CREDIT_WEI` env var. The kit's own
`pay_limit: 20000` credits (from the tool's permission) is checked first, in wei, as before.

**Fees:** the guard caps only what this signed transaction can take from the wallet (`value` plus maximum gas).
- The wholesale supply quote's total is goods plus storage, as the actual wholesale market card states. That total, in
  credits, is what the shop pays the wholesaler.
- The buyer-settlement fee schedule (`maroo.fees`: market fee bps and the network-fee share) applies to shop–buyer deals.
  It does **not** apply to this supplier charge, so do not add it to or subtract it from the quote.
- Before activating, the parent must verify `quote total (credits) × maroo.CREDIT_WEI == pay.wei`, exactly, in integers.
- Any fee owed separately from this transaction (one not included in the quote total) must be **reserved inside the 20 tOKRW
  authority**, so that `pay.wei + padded gas + separate fees ≤ 20 × 10**18`. It must never be ignored or treated as zero. The
  guard cannot see such fees, so this is the parent's check.

## Durable ledger

- The path is fixed at `<round-4>/.kit/gas_budget_guard.sqlite3` and comes from the Signer's root. Tools and output-dir arguments cannot change it.
- It uses `synchronous=FULL` and a bounded lock (`BEGIN IMMEDIATE`, 2 s timeout); contention fails closed with `GuardUnavailable`.
- `authority` (one row: mandate, role, tool, chain, cap) and `intents` (`CHECK(id = 1)`, which allows **one intent per lifetime**) are protected by
  triggers. No row can be deleted. The only allowed update is `presign → signed`, and it may set only `status`,
  `signed_hash` and `signed_at`; every other intent column must stay identical (trigger `intents_frozen_columns`).
- Order of operations: (1) a transaction admits the payment and commits the canonical preimage, its fields and sha256, with status `presign`,
  (2) the account signs, (3) the guard checks that keccak(raw) equals the signed hash and that the recovered sender is the shop, (4) a transaction
  stores `signed_hash`, (5) only then are the raw bytes returned to `maroo.pay` for broadcast. Raw transactions and keys are never stored or logged.
- After step (1), **nothing is released or retried**. This covers signer exceptions, timeouts, KeyboardInterrupt/cancel, a process
  dying, a DB failure after signing (raises `GuardUnavailable`, and nothing is broadcast), broadcast failure and on-chain revert. A
  `presign` row with no signed hash means "signed state unknown", and it never gets a new signature.

## Parent activation (exact)

1. Verify the sources against `evaluation/gas-guard-opus/MANIFEST.sha256`, then run:
   `.venv/Scripts/python.exe -m unittest evaluation/gas-guard-opus/test_slice1_validation.py evaluation/gas-guard-opus/test_slice2_ledger.py evaluation/gas-guard-opus/test_slice3_integration.py evaluation/test_market_runtime.py`
   (expected `Ran 30 tests … OK`), then `.venv/Scripts/python.exe -m unittest evaluation/gas-guard-opus/test_slice4_transition.py`
   (expected `Ran 2 tests … OK`; see `evaluation/gas-guard-opus/logs/final-green.txt`).
2. Check that `.kit/gas_budget_guard.sqlite3` does not exist yet. If it exists, read its `intents` row (read-only): an existing
   row means the lifetime intent is spent, and this authority is finished. **Never delete, reset, move or edit the ledger.**
   Doing so would be unauthorized new signing authority. New authority needs a separate, explicit mandate from the user;
   the parent cannot decide it.
3. Check the quote against the Fees rules above: `total × CREDIT_WEI == pay.wei`, any separately owed fee reserved, and
   `pay.wei + padded gas (+ reserved fees) ≤ 20 tOKRW`.
4. Activation itself means getting a `safe_supply_one` version that calls the standard `kit.pay(to, wei, data_hex, role='shop')`.
   That version must come through the official forge (`replaces: safe_supply_one@2`) and keep its qty-one validation. The guard does not edit generated tools.
   The Mind sees `GUARD_NOTE` every step. It says kit.pay is supported with no gas override, and that the mandate is **not
   authorization to execute until the parent activates it**.
5. The parent alone restarts the exact runtime: `.venv/Scripts/python.exe launch_round4.py` (prompts for the claim code).

## Boundaries / not covered

- One lifetime payment of at most 20 tOKRW in total, from the shop wallet only, through `safe_supply_one` only. No buyer payments.
- The guard does not check the recipient against a supplier allowlist. The generated tool and the parent's quote check own the `to` address.
- If someone starts the official kit directly (`scripts/round4/agent_kit.py run`) without `market_runtime`, there is no guard.
- No live keys, network calls, payments or restarts were used in testing. All wallets and the RPC are synthetic.
