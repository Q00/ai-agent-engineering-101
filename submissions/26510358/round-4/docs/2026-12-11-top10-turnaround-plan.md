# Hermes Shop Top-10 Turnaround Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Unblock Hermes Shop's 18-hour restock freeze, release the daily credit turnover ceiling under a 3-layer safety guard, restore competitive `0.97x–1.03x` pricing across 12 high-velocity `CORE_HOLD` SKUs, fix/expand the scenario harness, and steer sequential agent tool forges to reach Top 10 before Round 4 close.

**Architecture:** Owner-side harness files (`ops/` and `owner_limits.json`) remove sunk storage from `demand_signal` order costs, raise daily spend bounds while enforcing `min_balance=3,500,000`, `max_pay_per_call=100,000`, and a 60-unit/30-non-core stock cap, anchor pricing to `0.97x–1.03x` median with a policy-version bypass for immediate price drop, align `village_radar` 155-char forum ads with live offers, and upgrade `scenario_check.py` + `change_control.py` so the autonomous agent cleanly forges `memory → pay_guard → a2a_handler → stock_and_price → card_writer` without touching `tools/` directly.

**Tech Stack:** Python 3 (`unittest`, `httpx`, `json`, `statistics`), systemd user services via `ops/run_server.sh`, Agent Market HTTP API (`market.ourolabs.ai`).

**Spec:** `submissions/26510358/round-4/docs/2026-12-11-top10-turnaround-design.md`

## Global Constraints

- Only modify files inside `submissions/26510358/` (`AGENTS.md` invariant #1); never edit `scripts/`, `weeks/`, `roster/`, or other students' directories.
- Never manually edit `submissions/26510358/round-4/tools/*/logic.py` or `forge.json` (`AGENTS.md`: tools must be forged by the agent preserving `forge_runner.py` hash checks).
- Never squash commits or rewrite git history; commit after every completed task.
- Keep `submissions/26510358/round-4/notes.md` strictly with the three headers `RULES`, `NOW`, `FAILED` and total length `<= 2,800` chars.
- Preserve Patch 4.3 close tapering (`hours_left <= 36` caps perishable goals at `2`; `hours_left <= 12` sets goal to `0`).
- Every new/updated `ops/*.py` file must pass `python3 -m py_compile` and existing unit tests before committing.

## Review Focus

1. **Legacy negative-margin `CORE_HOLD` SKU (`Ge7c7a1f6` 크리넥스 where `unit_cost > median`)**: Unconditional `popular` admission must NEVER bypass the `unit_margin > 0 and lot_margin > 0` guard; reverse-margin SKUs must still get `goal = 0`. (Pinned in Task 3.)
2. **Pre-deploy forum post poisoning `G-14` immediately after restart**: A broken post written 15 minutes before deploy must not trigger `G-14` or a `change_control` rollback on `card_writer` because `G-14` filters by `ts >= CONTROL_START` and has `CRITERIA_VERSIONS[("G-14", "contract")] = 2`. (Pinned in Task 5.)
3. **Policy-version reprice bypass causing infinite 1-hour churn (`P-1`)**: The `policy_version` bypass in `price_targets()` must only clear the 60-min `set_at` buffer when the stored `price_targets.json["policy_version"]` differs from the current `PRICE_POLICY_VERSION`, and then persist the new version so subsequent ticks restore the 60-min buffer. (Pinned in Task 3.)
4. **C-grade-only `village_radar` callout truncation**: When the only stocked unit for a called-out buyer is C-grade (e.g., 계란 C with `>6h` left), `build_forum_ad_155` must either include that C-grade offer in the final 155-char string or drop the buyer's callout entirely—never emit `"배진선님 계란!"` without `"계란"` in the offer list. (Pinned in Task 4.)
5. **Existing ~20 legacy slow units triggering the Global Stock Cap on day 1**: With 28 units currently held (~20 non-core), `total_held >= 60` or `non_core_held >= 30` must NOT block `CORE_HOLD` refills, and must allow non-core `missed` direct buyer asks (`qty=1`) while `total_held < 70`. (Pinned in Task 3.)

---

### Task 1: Credit & Risk Limit Ceiling Release

**Files:**
- Modify: `submissions/26510358/round-4/ops/owner_desk.py:55-60,205-217`
- Modify: `submissions/26510358/round-4/owner_limits.json`
- Test: `submissions/26510358/round-4/ops/test_owner_desk.py`

**Interfaces:**
- Consumes: `owner_desk.clean_limits(body: dict) -> dict`, `owner_desk.limits() -> dict`, `owner_desk.BOUNDS`
- Produces: `owner_desk.BOUNDS["max_pay_per_day"] == (0, 10_000_000)`, `owner_limits.json` with `mode="fixed"`, `max_pay_per_day=5_000_000`, `max_pay_per_call=100_000`, `min_balance=3_500_000`, `max_loss_per_day=30_000` (consumed by Task 5 `E-15` and live `pay_guard`/`memory`)

- [ ] **Step 1: Write failing tests in `submissions/26510358/round-4/ops/test_owner_desk.py`**

Add a test method to `test_owner_desk.py` covering the new bounds and `auto_pct` validation:

```python
def test_daily_pay_bound_allows_5m_and_auto_pct_only_widens_daily(self):
    cleaned = od.clean_limits({
        "mode": "fixed",
        "max_pay_per_day": 5_000_000,
        "max_pay_per_call": 100_000,
        "min_balance": 3_500_000,
        "max_loss_per_day": 30_000,
    })
    self.assertEqual(cleaned["max_pay_per_day"], 5_000_000)
    self.assertEqual(cleaned["max_pay_per_call"], 100_000)
    self.assertEqual(cleaned["min_balance"], 3_500_000)
    auto_ok = od.clean_limits({"mode": "auto", "auto_pct": {"max_pay_per_day": 150.0, "max_pay_per_call": 10.0, "max_loss_per_day": 0.6}})
    self.assertEqual(auto_ok["auto_pct"]["max_pay_per_day"], 150.0)
    with self.assertRaises(ValueError):
        od.clean_limits({"auto_pct": {"max_pay_per_call": 25.0}})
    with self.assertRaises(ValueError):
        od.clean_limits({"auto_pct": {"max_pay_per_day": 250.0}})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=submissions/26510358/round-4/ops python3 -m unittest test_owner_desk -v`
Expected: FAIL with `ValueError: max_pay_per_day must be 0..1000000`

- [ ] **Step 3: Update `BOUNDS`, `clean_limits` in `ops/owner_desk.py` and set `owner_limits.json`**

In `submissions/26510358/round-4/ops/owner_desk.py`:
- Change `BOUNDS["max_pay_per_day"]` from `(0, 1_000_000)` to `(0, 10_000_000)`.
- In `clean_limits(body)`, allow `auto_pct["max_pay_per_day"]` in `0..200` while keeping `max_pay_per_call` and `max_loss_per_day` in `0..20` (`hi_pct = 200 if k == "max_pay_per_day" else 20`).

In `submissions/26510358/round-4/owner_limits.json`:
- Set `"mode": "fixed"`, `"max_pay_per_day": 5000000`, `"max_pay_per_call": 100000`, `"min_balance": 3500000`, `"max_loss_per_day": 30000`, preserve `"daily_tokens": 100000000`, `"round_end_estimate": "2026-12-14 23:59"`, `"round_end_note"`, and update `"note"` / `"set_at"` for `12-11` Top-10 turnaround.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m py_compile submissions/26510358/round-4/ops/owner_desk.py && PYTHONPATH=submissions/26510358/round-4/ops python3 -m unittest test_owner_desk -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add submissions/26510358/round-4/ops/owner_desk.py submissions/26510358/round-4/ops/test_owner_desk.py submissions/26510358/round-4/owner_limits.json
git commit -m "round-4: raise daily pay limit ceiling to 5M with 3.5M balance floor and 100k call cap"
```

---

### Task 2: Remove Sunk Storage from `demand_signal` Order Cost

**Files:**
- Modify: `submissions/26510358/round-4/ops/demand_signal.py:385-408`
- Test: `submissions/26510358/round-4/ops/test_demand_signal.py:45-56`

**Interfaces:**
- Consumes: `demand_signal.compute(now, ledger, ..., network_fee=420)`
- Produces: Each row in `demand_signal.compute(...)["rows"]` has `row["order_cost"] == network_fee` (excluding sunk `storage`), while top-level `out["estimated_storage_per_order"] == storage` remains preserved as a diagnostic field (consumed by Task 3 `harness_check.restock()` and Task 5 `E-14`).

- [ ] **Step 1: Update & add failing tests in `submissions/26510358/round-4/ops/test_demand_signal.py`**

Update `test_receipt_goods_grade_cap_and_own_order_charges` to assert sunk storage `35` is NOT deducted from `single_unit_margin` (only `420` network fee), and add a regression test for the 25,303-credit sunk storage outage:

```python
def test_sunk_storage_does_not_zero_out_profitable_targets():
    ledger = [settle("G08f8a849", "other", h / 20, amount=14700, buyer=f"b{h}") for h in range(100)]
    ledger += [supply("G08f8a849", 1, total=11039, qty=1)]
    own = supply("Ge7c7a1f6", 2, total=15000, qty=1, shop=ds.SHOP_NAME)
    own["data"]["storage"] = 25303
    out = ds.compute(NOW, ledger + [own], cache={}, visit_share=0.05)
    assert out["estimated_storage_per_order"] == 25303, out
    row = next(r for r in out["rows"] if r["sku"] == "G08f8a849")
    assert row["order_cost"] == 420, row
    assert row["net_margin"] > 0 and row["target"] >= 1, row
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 submissions/26510358/round-4/ops/test_demand_signal.py`
Expected: FAIL (`order_cost` is `25723` and `net_margin < 0`).

- [ ] **Step 3: Fix `order_cost` in `submissions/26510358/round-4/ops/demand_signal.py`**

At L396 in `compute()`, change `"order_cost": network_fee + storage` to `"order_cost": network_fee`. Keep `"estimated_storage_per_order": storage` at L405 unchanged for diagnostics.

- [ ] **Step 4: Run test to verify it passes**

Run: `python3 -m py_compile submissions/26510358/round-4/ops/demand_signal.py && python3 submissions/26510358/round-4/ops/test_demand_signal.py`
Expected: All `ok test_*` lines printed, exit 0.

- [ ] **Step 5: Commit**

```bash
git add submissions/26510358/round-4/ops/demand_signal.py submissions/26510358/round-4/ops/test_demand_signal.py
git commit -m "round-4: exclude sunk storage from demand_signal order_cost to unblock restock"
```

---

### Task 3: 12-SKU `CORE_HOLD`, Tight Global Stock Cap, and `0.97x–1.03x` Competitive Pricing

**Files:**
- Modify: `submissions/26510358/round-4/ops/harness_check.py:640-842,1055-1275,1340-1390,2000-2025`
- Test: `submissions/26510358/round-4/ops/test_harness_alerts.py`

**Interfaces:**
- Consumes: `demand_signal.lot_margin(row, qty, cap)`, `demand_signal.expected_price(row, cap, sell_factor)` (Task 2)
- Produces:
  - `harness_check.CORE_HOLD` (12 SKUs, total target 34 units)
  - `harness_check.PRICE_SHOPPED = {"Gab7c8b3d", "G08f8a849", "G159be1f8"}`
  - `harness_check.SELL_Q = 0.50`, `harness_check.SELL_MAX = 1.03`, `harness_check.PRICE_POLICY_VERSION = "2026-12-11-top10"`
  - `harness_check.GLOBAL_STOCK_CAP = 60`, `harness_check.NON_CORE_STOCK_CAP = 30`, `harness_check.MISSED_HARD_CAP = 70`
  - `ops/price_targets.json` with top-level `"policy_version": PRICE_POLICY_VERSION`
  - `harness_check.py` problem line lists up to `off[:8]` (instead of `off[:4]`)

- [ ] **Step 1: Write failing tests in `submissions/26510358/round-4/ops/test_harness_alerts.py`**

Add tests pinning all 4 behavior changes + Review Focus items #1, #3, #5:

```python
def test_price_targets_competitive_rice_and_policy_version_bypass(self):
    # 1) Rice B with 1 sale in 6h stays at 0.97x median (14,259), NOT 1.12x (16,464).
    # 2) Policy version mismatch bypasses 60m set_at buffer once, then subsequent tick with same policy_version keeps buffer.
    now = 1797000000
    ledger = (
        [{"kind": "settle", "ts": now - 1000, "data": {"sku": "G08f8a849", "grade": "B", "amount": 14700, "shop": "other"}} for _ in range(10)]
        + [{"kind": "settle", "ts": now - 600, "data": {"sku": "G08f8a849", "grade": "B", "amount": 14259, "shop": hc.SHOP_URL}}]
    )
    items = [{"sku": "G08f8a849", "grade": "B", "name": "독도사랑 새청무 쌀 5kg", "price": 16464, "units": ["u-1", "u-2"]}]
    # Pre-seed stale price_targets.json with old policy_version and fresh set_at (5 min ago)
    # Assert first call emits target == int(14700 * 0.97) (14259) and writes policy_version == hc.PRICE_POLICY_VERSION.
    # Assert second call 5 min later with same policy_version and slightly higher median keeps 14259 buffered.

def test_core_hold_lot_viability_admits_profitable_and_blocks_reverse_margin(self):
    # 1) G82c2dc86 (자반고등어, unit_margin > 0, lot_margin(qty=3) > 0, gone24=17%) IS admitted with goal == CORE_HOLD["G82c2dc86"].
    # 2) Ge7c7a1f6 (크리넥스, unit_cost=15618 > median=15200, unit_margin < 0) is STILL blocked (not emitted with goal > 0).
    # 3) G42d033fd (부추) is not in hc.CORE_HOLD.

def test_global_stock_cap_blocks_non_core_but_keeps_core_and_missed_under_70(self):
    # When total_held == 60 (or non_core_held == 30), non-core popular/WIDE_N/regular/top15 rows are omitted,
    # CORE_HOLD shortages are still emitted, and a direct missed ask (qty=1) is emitted while total_held < 70 (and blocked at 70).
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=submissions/26510358/round-4/ops python3 -m unittest test_harness_alerts -v`
Expected: FAIL (`G08f8a849` target spikes to `16464`; `G42d033fd`/missing SKUs mismatch; no stock cap).

- [ ] **Step 3: Implement `CORE_HOLD`, stock cap, and competitive pricing in `submissions/26510358/round-4/ops/harness_check.py`**

1. Update constants:
   - `PRICE_SHOPPED = {"Gab7c8b3d", "G08f8a849", "G159be1f8"}`
   - `SELL_Q = 0.50`, `SELL_MAX = 1.03`, `PRICE_POLICY_VERSION = "2026-12-11-top10"`
   - `GLOBAL_STOCK_CAP = 60`, `NON_CORE_STOCK_CAP = 30`, `MISSED_HARD_CAP = 70`
   - `CORE_HOLD`:
     ```python
     CORE_HOLD = {
         "G08f8a849": 5, "Gab7c8b3d": 4, "G159be1f8": 3, "G02f9f99c": 3,
         "G82c2dc86": 3, "G045659e8": 2, "G1f5bc355": 2, "G00c60e91": 2,
         "G6e208aec": 2, "G5e1cf31d": 2, "G65142db1": 2, "Ge7c7a1f6": 2,
     }
     ```
2. In `restock()`:
   - Admit all `CORE_HOLD` SKUs into `popular` unconditionally (do not drop on `n < 15` or `gone24 > 0.15 * n`).
   - For `sku in CORE_HOLD` with `d = dem.get(sku)`: compute `lot_qty = min(3, CORE_HOLD[sku])`, `sale_p = forecast_price(sku, uplift_ok({"staple": True, "name": nm}))`, `unit_net = sale_p - sale_p * d.get("market_fee_bps", 100) // 10000 - 210 - d["unit_cost"]`, and require BOTH `unit_net > 0` AND `lot_margin(d, lot_qty, sale_p) > 0` to keep `goal > 0` (otherwise `goal = 0` to strictly uphold the reverse-margin Anti-Goal).
   - Compute `total_held = sum(mine.values())` and `non_core_held = sum(v for k, v in mine.items() if k not in CORE_HOLD)`. Define `non_core_paused = (total_held >= GLOBAL_STOCK_CAP or non_core_held >= NON_CORE_STOCK_CAP)`.
   - Gate all non-`CORE_HOLD` generators (`missed` allowed only when `total_held < MISSED_HARD_CAP`; non-core `popular`, `dem.items()` non-core, `WIDE_N`, `regular`, `asks` non-core, `top15` non-core skipped whenever `non_core_paused`).
3. In `price_targets()`:
   - For `x["sku"] in PRICE_SHOPPED` and `grade in ("A", "B")`: set `target = max(int(med12 * 0.97), floor)` normally; if `(ours6.get(x["sku"], 0) >= 3 and len(x.get("units") or []) <= 1) or surge_day`, allow up to `min(int(med12 * 1.02), max(int(med12 * 1.00), floor))`.
   - For non-`PRICE_SHOPPED` `CORE_HOLD` A/B: default `1.00x` median, surge (`scarcity` or `surge_day and not stale`) capped at `1.05x` (`min(int(med12 * 1.05), max(p75, int(med12 * 1.03)))`), and if stalled (`stale`) drop to `max(int(med12 * 0.97), floor)`. Remove the 72h 크리넥스 warranty premium block (L800–803).
   - Read `prev_doc = json.loads(...)` and `same_policy = (prev_doc.get("policy_version") == PRICE_POLICY_VERSION)`. Only apply the 60-minute `set_at` buffer when `same_policy` is `True`; write `"policy_version": PRICE_POLICY_VERSION` into `ops/price_targets.json`.
4. At L2005 & L2022, widen `off[:4]` to `off[:8]`.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m py_compile submissions/26510358/round-4/ops/harness_check.py && PYTHONPATH=submissions/26510358/round-4/ops python3 -m unittest test_harness_alerts test_buy_forge -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add submissions/26510358/round-4/ops/harness_check.py submissions/26510358/round-4/ops/test_harness_alerts.py
git commit -m "round-4: expand CORE_HOLD to 12 profitable SKUs, add 60/30 stock cap, and anchor pricing to 0.97-1.03x"
```

---

### Task 4: Forum Ad 155-Char Callout-Offer Consistency (`village_radar.py`)

**Files:**
- Modify: `submissions/26510358/round-4/ops/village_radar.py:25-60,126-195`
- Test: `submissions/26510358/round-4/ops/test_village_radar.py`

**Interfaces:**
- Consumes: `harness_check.CORE_HOLD` SKU ordering (12 SKUs)
- Produces: `village_radar.PRIORITY_SKUS` (12 SKUs), `village_radar.build_forum_ad_155(...) -> str` where `len(ad) <= 155` and every called-out `item_label` in the callout prefix appears in the selected offers (verified by Task 5 `G-15`).

- [ ] **Step 1: Write failing tests in `submissions/26510358/round-4/ops/test_village_radar.py`**

Add tests pinning Review Focus #4 and snack suppression:

```python
def test_callout_never_mentions_item_missing_from_155_char_offers(self):
    # Catalog has 5 B-grade items (including a non-core snack) plus 1 C-grade egg with 12h left.
    # Target list includes a buyer wanting 계란.
    # Assert: len(ad) <= 155; if "계란" appears before "!", "계란" MUST also appear in the price offers after "!".
    # Also test C-grade egg with only 4h left (< 6h): must NOT be called out or prioritized ahead of core A/B.

def test_core_hold_ranks_ahead_of_non_core_snacks(self):
    # Given CORE_HOLD rice/kimchi/mackerel + non-core snack 왕소라, assert core items appear first and len(ad) <= 155.
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=submissions/26510358/round-4/ops python3 -m unittest test_village_radar -v`
Expected: FAIL (`계란` appears in callout `"배진선님 계란!"` but is dropped from offers).

- [ ] **Step 3: Update `PRIORITY_SKUS` and `build_forum_ad_155` in `submissions/26510358/round-4/ops/village_radar.py`**

1. Sync `PRIORITY_SKUS` to the 12 `CORE_HOLD` SKUs (matching Task 3 order).
2. In `build_forum_ad_155`:
   - Filter out items expiring within `3h` (for C-grade offers, require `>= 6h` left to be eligible for callouts or core C priority).
   - Sort `live` by priority tier: `(0 if core & A/B else 1 if core & C & >=6h else 2 if A/B else 3, _sku_rank(sku), grade_order, price)`.
   - Pack offers first (reserving space or iteratively validating callouts): for each candidate callout `(lbl, names)`, only keep it if at least one chosen offer matches `lbl` (via `short_label` / `INTENT_RULES` words); if a called-out core item was crowded out by lower-priority offers, promote its offer into `chosen` before packing remaining offers; if it still doesn't fit within `max_chars`, drop that callout group.

- [ ] **Step 4: Run test to verify pass**

Run: `python3 -m py_compile submissions/26510358/round-4/ops/village_radar.py && PYTHONPATH=submissions/26510358/round-4/ops python3 -m unittest test_village_radar -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add submissions/26510358/round-4/ops/village_radar.py submissions/26510358/round-4/ops/test_village_radar.py
git commit -m "round-4: enforce callout-offer consistency and 12-SKU priority in village_radar 155-char ads"
```

---

### Task 5: Audit & Strengthen Scenario Suite + Change Control Reset

**Files:**
- Modify: `submissions/26510358/round-4/ops/scenario_check.py:694-701,758-783,865-891,964-975` (plus append new `@check` functions `E-14`, `E-15`, `G-15`, `I-13`)
- Modify: `submissions/26510358/round-4/ops/change_control.py:33-55`
- Test: `submissions/26510358/round-4/ops/test_scenario_check.py`, `submissions/26510358/round-4/ops/test_price_contracts.py`, `submissions/26510358/round-4/ops/test_change_control.py`

**Interfaces:**
- Consumes: `demand_signal.json` (`order_cost`, `rows`), `owner_limits.json`, `agent_limits.json`, `village_radar.json` (`forum_ad_155`), `change_control.CONTROL_START`, `harness_check.CORE_HOLD`, `harness_check.PRICE_SHOPPED`
- Produces:
  - Fixed checks: `G-5` replay (`kit.shop_url`), `G-10` (A/B held top15 only, `CRITERIA_VERSIONS=2`), `G-14` (`sev 2`, `ts >= CONTROL_START`, `card_writer` own bugs only, `CRITERIA_VERSIONS=2`), `E-12` (core 6 words)
  - New checks: `E-14` (`contract`, `harness`, `sev 1`, `problem=False`), `E-15` (`contract`, `memory`, `sev 2`, `problem=True`), `G-15` (`contract`, `village_radar`, `sev 2`, `problem=False`), `I-13` (`loop`, `harness`, `sev 2`, `problem=False`)

- [ ] **Step 1: Write failing tests in `submissions/26510358/round-4/ops/test_scenario_check.py`**

Add unit tests covering all 4 fixed scenarios + 4 new scenarios + Review Focus #2:

```python
def test_g5_card_price_probe_supplies_shop_url(self):
    # Verify _card_price_probe passes when card_writer reads kit.shop_url.

def test_g10_ignores_c_only_top15_and_checks_ab_held_top15(self):
    # When top15 has rice B (in head) and egg C-only (not in head), G-10 passes.
    # When egg B IS held and missing from card[:160], G-10 fails.

def test_g14_sev2_ignores_pre_control_start_posts_and_catches_over_160(self):
    # Pre-CONTROL_START bad post -> pass; post-CONTROL_START >160 chars or literal placeholder -> fail (sev 2).

def test_e14_detects_sunk_storage_order_cost_and_zero_core_targets(self):
    # order_cost=25723 -> fail; order_cost=420 with profitable CORE_HOLD target>=1 -> pass.

def test_e15_detects_shrunk_agent_daily_limit_and_memory_errors(self):
    # agent max_pay_per_day=317936 vs owner 5_000_000 -> fail (tool='memory', problem=True).
    # agent max_pay_per_day=5_000_000 and no memory limits errors in 6h -> pass.

def test_g15_detects_callout_offer_mismatch_and_overpriced_staple_ad(self):
    # "[Hermes] 배진선님 계란! 새청무쌀5kg B14259" (missing 계란 in offers) -> fail.
    # "[Hermes] 김진혁님 쌀! 새청무쌀5kg B16464" when median=14700 (>1.05x) -> fail.
    # "[Hermes] 김진혁님 쌀! 새청무쌀5kg B14259 | 단골5%" -> pass.

def test_i13_detects_forge_thrash_and_restock_drought(self):
    # card_writer forges_24h>=5 + short_forge_blocked>=3 -> fail.
    # hours_since_restock=2.5 with buyable CORE_HOLD shortage -> fail.
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=submissions/26510358/round-4/ops python3 -m unittest test_scenario_check test_price_contracts test_change_control -v`
Expected: FAIL (`e14_*`, `e15_*`, `g15_*`, `i13_*` missing; `G-5`/`G-10`/`G-14` assertions fail).

- [ ] **Step 3: Implement scenario fixes, new checks, and `change_control.py` update**

In `submissions/26510358/round-4/ops/change_control.py`:
- Update `CONTROL_START` to current rollout epoch timestamp (`int(time.time())` frozen as integer literal at implementation time with `12-11` comment).
- Add `("G-10", "contract"): 2` and `("G-14", "contract"): 2` to `CRITERIA_VERSIONS`.

In `submissions/26510358/round-4/ops/scenario_check.py`:
1. **`_card_price_probe` (L972)**: add `"shop_url": "https://shop.hermes-market.shop"` to mock `Kit`.
2. **`g10_card_leads_with_best_sellers` (L758)**: filter `held` to top15 SKUs that exist in `ctx["catalog"]` with `grade in ("A", "B")` and non-empty `units`. Keep `globals()[k]` check and add guidance to shorten the 60-char boilerplate headline.
3. **`g14_forum_radar_ad` (L865)**: change decorator severity `1` → `2`. Check (a) `bad_literal` or `not reads_radar` in `card_writer/logic.py`, and (b) any `card_writer` posted forum text in `logs/react.jsonl` with `ts >= CONTROL_START` (within 1h) that contains `"forum_ad_155"` or `len(text) > 160`.
4. **`e12_staples` (L694)**: check `("쌀", "계란", "총각김치", "취나물", "고등어", "삼겹살")`.
5. **Add `E-14` (`e14_demand_signal_health`)**: `@check("E-14", "contract", "harness", 1, problem=False)` — inspect `ops/demand_signal.json`; fail if any row has `order_cost > 2000`, or if profitable `CORE_HOLD` SKUs (`median_b` and `unit_cost` imply positive unit net margin) all have `target == 0`.
6. **Add `E-15` (`e15_memory_daily_limit`)**: `@check("E-15", "contract", "memory", 2, problem=True)` — inspect `owner_limits.json`, `agent_limits.json`, and 6h `logs/react.jsonl` `memory(mode=limits)` calls; fail if `agent_limits["max_pay_per_day"] < min(owner_limits["max_pay_per_day"], 1_500_000)` or any recent `memory(mode=limits)` call returned `ok: false` after `tools/memory/forge.json["forged_at"]`, with clear forge guidance (`TOP15_ALLOWANCE=5_000_000`, `max_pay_per_call>=100_000`, `NoneType` guards).
7. **Add `G-15` (`g15_village_radar_ad_quality`)**: `@check("G-15", "contract", "village_radar", 2, problem=False)` — inspect `ops/village_radar.json["forum_ad_155"]` and `ops/price_targets.json`/`benchmark.json`; fail if `len(ad) > 155`, any item label called out before `"!"` is absent from the offer text after `"!"`, or any `PRICE_SHOPPED` A/B price advertised in `ad` exceeds `1.05 * market_median`.
8. **Add `I-13` (`i13_forge_thrash_or_restock_drought`)**: `@check("I-13", "loop", "harness", 2, problem=False)` — fail if (a) any tool has `forges_24h >= 5` and `logs/hermes-loop.jsonl` has `>= 3` `short_forge_blocked` for that tool since `CONTROL_START`, OR (b) `hours_since_restock >= 2.0` while `report["restock"]` has at least one buyable `CORE_HOLD` shortage (`target_held > held_now`).

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m py_compile submissions/26510358/round-4/ops/scenario_check.py submissions/26510358/round-4/ops/change_control.py && PYTHONPATH=submissions/26510358/round-4/ops python3 -m unittest test_scenario_check test_price_contracts test_change_control -v`
Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add submissions/26510358/round-4/ops/scenario_check.py submissions/26510358/round-4/ops/change_control.py submissions/26510358/round-4/ops/test_scenario_check.py submissions/26510358/round-4/ops/test_price_contracts.py submissions/26510358/round-4/ops/test_change_control.py
git commit -m "round-4: fix G-5/G-10/G-14/E-12 scenarios, add E-14/E-15/G-15/I-13 guardrails, and reset change_control"
```

---

### Task 6: Agent Steering, Priority Queue, Dry-Run Gate & Service Restart

**Files:**
- Modify: `submissions/26510358/round-4/ops/task_priority.json`
- Modify: `submissions/26510358/round-4/ops/goal_patches.json`
- Modify: `submissions/26510358/round-4/notes.md` (strictly `<= 2,800` chars, `RULES`/`NOW`/`FAILED` only)

**Interfaces:**
- Consumes: All changes from Tasks 1–5
- Produces: Synchronized agent strategy + priority ordering, verified live dry-run outputs (`demand_signal.json`, `harness_check.json`, `price_targets.json`, `village_radar.json`, `scenario_check.json`), and restarted `shop-kit` / `shop-desk` services via `ops/run_server.sh restart`.

- [ ] **Step 1: Update `ops/task_priority.json`**

Ensure ranking order:
- `rank -4`: `E-15` / `memory` limits & `운영 한도 먼저 갱신`
- `rank -3`: `[S1 a2a_handler]` and `E-13 pay_guard` / `pay_guard` buy unblock
- `rank -2`: `[S2 a2a_handler]` (10 replay fixes) and `공급창` restock
- `rank -1`: `목표가와 2% 넘게 다른 상품` / `P-1 stock_and_price` / `포럼 미충족 수요와 현재 재고가 일치`
- `rank 0`: `[S2 card_writer]` / `G-10` / `G-14` / `I-11 card_writer` (never preempts `memory`, `pay_guard`, or `a2a_handler`)

- [ ] **Step 2: Update `ops/goal_patches.json` and `notes.md`**

- Replace the 12-10 `HYPER-HERMES` `STRATEGY` entry in `ops/goal_patches.json` with `STRATEGY 12-11 (TOP-10 TURNAROUND)`: 12-SKU `CORE_HOLD`, `0.97–1.03x` pricing, 5M daily limit (`min_balance 3.5M`, `max_pay_per_call 100k`), 60/30 stock cap, 155-char callout-consistent forum ads, and the 5-step sequential forge plan (`1. memory -> 2. pay_guard -> 3. a2a_handler -> 4. stock_and_price -> 5. card_writer`).
- Update `notes.md` (`RULES`/`NOW`/`FAILED` only, verified `<= 2,800` chars) with the 12-11 owner strategy and cleared stale blockers.

- [ ] **Step 3: Run full test suite and live harness dry-run**

Run:
```bash
python3 -m py_compile submissions/26510358/round-4/ops/*.py
python3 submissions/26510358/round-4/ops/test_demand_signal.py
PYTHONPATH=submissions/26510358/round-4/ops python3 -m unittest discover -s submissions/26510358/round-4/ops -p 'test_*.py'
python3 submissions/26510358/round-4/ops/harness_check.py
```

Verify every Spec Section 6.1 dry-run gate on the generated files:
- `ops/demand_signal.json`: `all(r["order_cost"] <= 500 for r in rows)` and profitable `CORE_HOLD` SKUs have `target >= 1`.
- `harness_check.json["restock"]`: contains buyable `CORE_HOLD` shortage rows (`target_held > held_now`).
- `ops/price_targets.json`: `policy_version == "2026-12-11-top10"` and `G08f8a849` B `target` is in `14,000..15,000`.
- `ops/village_radar.json["forum_ad_155"]`: `len <= 155`, every called-out item label appears in offers.
- `ops/scenario_check.json`: `G-5` PASS, `G-10` PASS, `G-14` PASS, `E-14` PASS, `G-15` PASS, `E-15` FAIL (actively directing agent to forge `memory`).
- `notes.md`: `len <= 2800` and exact headers `RULES`, `NOW`, `FAILED`.

- [ ] **Step 4: Commit steering changes**

```bash
git add submissions/26510358/round-4/ops/task_priority.json submissions/26510358/round-4/ops/goal_patches.json submissions/26510358/round-4/notes.md
git commit -m "round-4: align agent strategy, task priorities, and notes for Top-10 turnaround"
```

- [ ] **Step 5: Restart shop services and verify startup**

Run:
```bash
submissions/26510358/round-4/ops/run_server.sh restart
systemctl --user status shop-kit shop-desk --no-pager | head -n 40
```
Expected: Services active (running) and `logs/agent-kit.log` begins a fresh cycle targeting `E-15 memory` / `stock_and_price` / `pay_guard` without `short_forge_blocked` thrash.
