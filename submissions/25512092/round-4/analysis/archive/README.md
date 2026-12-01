# analysis/archive: Claude Code's working files for Round 4 (copied from its scratchpad on 12/01)

These are the scripts, drafts, test sandboxes and outputs Claude Code made while running choo-chu. They were kept in a temporary folder until 12/01 and were copied here so the discarded attempts are part of the record. They are kept as they were, including bugs, dead ends and older versions.

Left out:
- Copies of `analysis/data/`: collected market data, which is never committed.
- `__pycache__`.
- The Chrome profile from a page test (`jscheck/prof`), because it held cookies.
- Two copies of `meshkit.json`, because they hold keys.
- One 20 MB dry-run log (`dry/restock_log.jsonl`).
- Copies of course pages: the week-12/13 lecture HTML and ROUND4.md.

Paths inside the scripts point to the old scratchpad folder.

## Operations (monitoring, reports, owner chat)
- `alert.py`: the monitor. It logs sales to reports/sales_log.md, alerts on a kit stop, tool errors or stuck customers, and reopens the 8800 page after 5 min of silence.
- `alert_state.json`: the keys alert.py has already alerted on.
- `watchdog.py`, `watchdog.log`: the earlier away-time watchdog (11/2x) and its log.
- `alarm.log`: output of the supply-window alarm (analysis/window_alarm.py) while it ran.
- `away_summary.py`: refreshed the 3-line summary at the top of reports/away_2026-11-29.md every 15 min.
- `hourly.py`: writes one hourly section of the away report. `h1.md` … `h43.md` are its outputs.
- `back.py`: a summary since the 11/26 18:26 rule, for the owner's return.
- `checkpoint.py`, `checkpoint2.py`, `checkpoint3.py`: status checkpoints (sales, stock, balance) from 11/25 on. `cp2_out.txt` and `cp3_out.txt` are their outputs.
- `sales_report.py`: sales table since 11/26 15:00.
- `funnel.py`: last-24 h funnel (messages → checkouts → payments).
- `comp.py`: comparison over the 11/25 market ledger.
- `mkt.py`, `mkt_out.json`: market catalog pull and its summary.
- `owner_chat.py`: sends one owner-chat message to the local mini app. It never prints the access key.
- `chat_last.json`: the last app chat, read back after an owner order.
- `restart_kit.ps1`: restarts the kit with the same arguments.
- `set_llm.py`: switched agent.json llm between the shim and the market model.
- `k.txt`: a copy of one kit console start-up. The wallet addresses and the tunnel in it are public.
- `notes.md.bak-1129-1906`, `notes_backup_1128.md`: backups of notes.md before edits.
- `owner_memo.bak-1201-1400`: backup of app/owner_memo.txt before the 12/01 rice-line change.
- `memo_draft_list.txt`: a purchase list drafted for the memo (sent to the owner first).
- `hold_now.json`, `stock_1416.txt`, `stock_1503.json`, `stock_now.txt`, `stock_reply.json`: stock snapshots.
- `msg_stock*.txt`: owner-chat messages asking the agent to run stock.

## Forging (send once, judge by hash)
- `forge_job.py`, `forge_job2.py`, `forge_job3.py`: wait for a safe moment (after a supply window, agent idle, no customer waiting), send one forge order, then compare the logic/test hashes with the ref. They never retry. v3 adds a not-before/not-after window.
- `run_night.sh`, `run_night2.sh`: the 12/01 and 12/02 night forge runs of draft G. They restore the v28 ref on failure.
- `night_forge.txt`: output of the 12/01 03:11 forge. It failed because the model typed `claimmed_from` in the test.
- `night_forge2.txt`: output of the 12/02 run. It is written when the run happens.
- `msg_forge_liq.txt`, `msg_forge_sh.txt`, `msg_forge_quote.txt`, `msg_forge_quote2.txt`: the forge orders sent in the owner chat.
- `n0_quote.txt`: line-count marker used by a quote forge check.
- `split_check.js`: checks where the page's app_ref_code splits logic into logic1/logic2.
- `idx.js`, `page.js`: the mini app's page script, pulled out to check that split and the tool registration.
- `jscheck/`: DOM dumps from the page check.
- `compactor.py`: shrinks Python source (whitespace, comments) to fit the forge token limit.

## shop_handler drafts and tests
- `cut/A` … `cut/H`, `cut/Gfull`: rice-matching drafts.
  - A: price only.
  - B: price + matching.
  - C: matching only.
  - D: C + exclusions. 3,266 tokens; the forge timed out.
  - E: a trimmed D.
  - F: D with shorter exclusions. 3,041 tokens; not forged.
  - G: F with 3 test asserts moved to test_full. 2,878 tokens.
  - H: G with `claimed_from` written once. 2,871 tokens; the 12/02 retry.
- `cut/empty_*`, `cut/shared_*`, `cut/e_*`, `cut/s_*`, `cut/kitlike*`: test runs of each draft in an empty folder, with the catalog, and with a copy of the live data files.
- `cut/runtest.py` runs a draft's test.py in a folder.
- `cut/measure.py` measures the forge JSON's token count (o200k) and sha.
- `cut/replay.py` replays real customer messages through v28 and a draft.
- `cut/replay_D.txt`: replay output for draft D.
- `simrice/`: the folder the replays ran in (data copies left out).
- `check1h.py`: checks 1 h after the liquidation forge.
- `check6h.py`: checks 6 h after a shop_handler forge.
- `rice6h.py`: checks 6 h after the 12/01 memo rice-line change.
- `rice_price_daily.py`: refreshes the rice price in the memo once a day.
- `compare2h.py`: before/after comparison for the forum change.
- `replay_b.py`, `replay_b2.txt` … `replay_b10.txt`: 48 h replays of shop_handler versions on a rebuilt inventory.
- `replay24.py`, `rp24/`, `rp24_*.json`: 24 h replays of the v23/v24 variants.
- `rp_*.json`, `rp/`, `rpb/`: other replay outputs (before/after/compact/ref, v22–v27).
- `sh_v27.py`, `sh_v27_pre.py`, `sh_v27b.py`, `sh_before.py`, `sh_after.py`, `sh_compact.py`: shop_handler logic versions compared in the replays.
- `sh_test_*.py`, `old_sh_test.py`: shop_handler test versions (B, B2, B3, compacted, full, v27).
- `v23_logic.py`, `v24_logic.py`, `v24c_logic.py`, `vc_logic.py`: older shop_handler candidates.
- `hcheck.py`: quick run of a handler logic with a fake kit.
- `sim.py`, `sim2.py`, `sim3.py`: matching simulations over real messages.
- `harness.py`: local forge harness. It signs like the kit and runs a ref tool in a sandbox.
- `results.json`: shim benchmark results (Sonnet vs others).
- `shim_retest.py`: rebuilds the kit's model request to retest the claude -p shim.

## quote, restock_list and other tools
- `q_v7_pre.py`, `q_v8.py`, `q_v9.py`, `q_v10.py`, `q24_logic.py`, `q_1579506.py`, `q_2cdfdbd.py`, `q_eb7ebb3.py`: quote logic versions. A hash suffix names the commit the version came from.
- `q_test_new.py`, `q_test_v7.py`, `q_v8_test.py`: quote tests.
- `qcheck.py`, `icheck.py`: run quote with a fake kit.
- `q.py`: pulls quote calls out of react.jsonl.
- `quote_check.py`, `quote_check2.py`: compare what quote said with what the agent replied.
- `rl_logic_c.py`, `rl_test_new.py` … `rl_test_new7.py`, `rl_check.py`, `rlc/`, `x1/`, `x2/`: restock_list logic, tests and fake-market checks.
- `dryrun_restock.py`, `dry/`: restock_list v2 dry run against a fake market.
- `draft_buy.py`: purchase list built from no-match inquiries (48 h).
- `stock_test_new.py`: stock tool test.
- `a2a_test.py`, `a2a_v7.py`: A2A calls to our agent, to test its replies and checkout fields.
- `api/`: market API snapshots (catalog, clearing, demand, inventory, ledger, restock, root card).
- `catalog_1126.json`, `catalog_now.json`: catalog snapshots.

## Sandboxes (generated folders)
- `h24` … `hz2`, `hB2`, `hB3`, `hBr`, `ha` … `hxo`, `t1128a` … `t1128n`, `v21a` … `v23b`, `full`, `repro`, `refrun*`: forge-test sandboxes. In each, `root/` holds copied round-4 files and `tools/` the candidate tool. Each one ran one tool test or replay.
- `refold/`, `refx/`, `shc/`, `xa/`, `xb/`, `xo/`, `xv8/`, `xv9/`, `xv10/`, `compact/`, `hi_ref/`, `altref/`, `liq/`: copies of ref tools (old, compacted, liquidation) used in comparisons.
- `cat_ok/`, `cat_missing/`, `cat_corrupt/`, `cat_schema/`, `medtest/`, `dbg*/`, `eq/`, `v5sim/`: tests of catalog and median file handling, debugging runs, and a kit v5 simulation.
