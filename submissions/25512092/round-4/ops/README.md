# ops: scripts the running background jobs use

Run everything from the round-4 folder. Outputs go to ops/out/ (not committed). Nothing here prints keys or tokens.

| Script | What it does |
|---|---|
| monitor_daily.sh `<final epoch>` | Runs alert.py until the next 12:00, then the next day, until the final epoch. Stops with alert.py's code on any alert. |
| alert.py `<dir> <end epoch>` | Monitor: sales to reports/sales_log.md; stops on agent stop, consecutive tool or model failures; reopens the 8800 page after 5 min without an answer. |
| wait_model.sh `<end epoch>` | After a model-desk outage stopped the monitor: waits for recovery, notes the outage, restarts alert.py. |
| daily_summary.py `<dir> <end epoch>` | Every 13:00: one line in reports/away_2026-11-30.md (balance, payments, revenue, expired, outages) and commits it. |
| owner_chat.py `<dir> <message file>` | Sends one owner-chat message to the local app as 사장. |
| forge_job3.py `<dir> <tool> <message file> <from> <until>` | One forge order at a safe moment, judged only by ref vs tool hashes, never retried. |
| run_night4.sh | 12/07 03:00-05:30 draft I forge (forge_job3.py), restores the v29 ref on failure, then sig24.py on success. |
| sig24.py `<dir> <forge epoch>` | 24 h before/after count of signature-failure complaints per checkout. |
| intro_call2.py `<dir> <not after epoch>` | One set_intro call with the approved intro (12/06), minus sold-out items, at a quiet moment. |

The 23:55 log commit and push is analysis/daily_logs_commit.py.
