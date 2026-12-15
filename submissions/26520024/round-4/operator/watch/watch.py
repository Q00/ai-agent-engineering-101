"""Unattended watch (owner away, 2026-11-27 evening): every hour read the shop's state (mon.py), ask one model for a
judgment, and apply only whitelisted, reversible changes to strategy DATA (the refill list, an ask of a refill item).
It never edits code, never restarts anything, never touches the budget, the server or git. Everything is logged to
watch/log.md for the owner."""
import json, os, subprocess, sys, time
from pathlib import Path
W = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(W / "gateway"))
import claude_cli  # noqa: E402

LOG = W / "watch/log.md"
EVERY = int(os.environ.get("WATCH_EVERY", "3600"))
SYSTEM = """You watch a shop agent ("정직한 Daintlab마트") in a classroom market simulation while its owner is away. You are
given the hourly state report. Decide whether anything should change, by the owner's rules below, and answer with ONE
JSON object and nothing else:
{"summary": "<3-5 short lines in Korean for the owner: sales, customers, anything odd>",
 "actions": [{"do": "set_keep", "sku": "<SKU in the refill list>", "keep": <2-4>, "why": "..."},
             {"do": "set_ask", "sku": "<SKU in the refill list>", "grade": "A|B|C", "ask": <int>, "why": "..."}],
 "alert": "<empty, or one line when a human is needed: processes not running, no answers for an hour, cost runaway>"}
"actions" is usually []. The owner's rules:
- The shop lives on 새청무 쌀 5kg G08f8a849: 41 units earned +224,000 in three days at our floor prices (A 18,300,
  B 17,900, C 12,500), far above the market median (about 12,000). The market price, "crowded" and "falling" say
  NOTHING about it. Judge it only by the profit on OUR OWN 새청무 sales shown in the report (never 햅쌀 2kg or any
  other item's sales): keep 4 while they average +2,500 or more, or when the report shows none (a stock-out is no
  reason to lower). Lower it to 2 only when our last three 새청무 sales averaged under +1,500, or when our units sat
  IN STOCK unsold for two hours ("have" above 0 the whole time); raise it back to 4 once they sell.
- You cannot set any keep below 2, and you cannot switch an item off: on 2026-12-03/04 the watch set rice, 김치, 멸치
  and 커피 to 0 one by one from guessed costs, and the shop had nothing to sell for a day. The owner switches items
  off. The gateway's refill pilot already refuses buys that do not pay. Never raise a keep that the owner left at 0,
  and never ask for more than 4. Say in the summary when an item keeps losing money.
- set_ask only to correct an obvious error on a refill item: a higher grade priced under a lower grade of the same
  SKU, or an ask far under what that grade sold for in the report. Never lower an ask that is selling.
- Nothing else can be changed by you. No perishables, no new SKUs, no code, no restarts. When in doubt, do nothing
  and say what you saw in the summary.
- Normal numbers: 15-40 customer talks an hour, answers under 30 s, cost 3-6 USD an hour (up to 10 on a market day),
  toolsmith cost near 0. A toolsmith cost above 5 USD in an hour, no talks at all for an hour in daytime, or no
  processes are alerts."""


def log(text):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(text.rstrip() + "\n")


def atomic(path, obj):
    tmp = path.with_suffix(".watchtmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def apply(actions):
    done = []
    st_p, pr_p = W / "state/brief.json", W / "round-4/prices.json"
    for a in (actions or [])[:4]:
        try:
            st = json.loads(st_p.read_text(encoding="utf-8"))
            skus = {t["sku"]: t for t in st.get("refill") or []}
            sku = str(a.get("sku"))
            if sku not in skus:
                done.append(f"REFUSED {a}: not in the refill list"); continue
            if a.get("do") == "set_keep":
                k = int(a["keep"])
                old = skus[sku]["keep"]
                if not 2 <= k <= 4 or not old:      # never switches an item off or on: the owner does (2026-12-04)
                    done.append(f"REFUSED {a}: keep out of range, or the owner left it at 0"); continue
                skus[sku]["keep"] = k
                atomic(st_p, st); done.append(f"keep {sku}: {old} -> {k} ({a.get('why')})")
            elif a.get("do") == "set_ask":
                p = json.loads(pr_p.read_text(encoding="utf-8")); ask, g, n = int(a["ask"]), a.get("grade"), 0
                for v in (p.get("by_sku", {}).get(sku) or {}).values():
                    cur = v.get("ask")
                    if v.get("grade") == g and isinstance(cur, (int, float)) and 0.7 * cur <= ask <= 1.5 * cur and ask != cur:
                        v["ask"] = ask; v["haggle_min"] = int(ask * 0.85); v["source"] = "watch"; n += 1
                if n:
                    atomic(pr_p, p); done.append(f"ask {sku} {g}: -> {ask} on {n} unit(s) ({a.get('why')})")
                else:
                    done.append(f"REFUSED {a}: no unit of that grade, or the change is over the allowed range")
            else:
                done.append(f"REFUSED {a}: unknown action")
        except Exception as e:
            done.append(f"FAILED {a}: {type(e).__name__}: {e}")
    return done


def once():
    rep = subprocess.run([sys.executable, str(W / "watch/mon.py")], capture_output=True, text=True, timeout=300, cwd=str(W))
    report = "\n".join(l[:420] for l in (rep.stdout + rep.stderr).splitlines())[:9000]
    stamp = time.strftime("%m-%d %H:%M")
    try:
        out = claude_cli.call(claude_cli.OPUS, SYSTEM, "The state report:\n\n" + report, timeout=240)
        text = out["text"] if isinstance(out, dict) else str(out)
        d = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except Exception as e:
        log(f"\n## {stamp}\n- the judgment call failed ({type(e).__name__}: {str(e)[:200]}); nothing changed.\n")
        (W / "watch/last_report.txt").write_text(report, encoding="utf-8")
        return
    done = apply(d.get("actions"))
    key = [l for l in report.splitlines() if l.startswith(("books:", "usage:", "answers", "talks by hour", "sales 1h"))]
    log(f"\n## {stamp}\n" + str(d.get("summary", "")).strip() + "\n"
        + ("".join(f"- 조치: {x}\n" for x in done) if done else "- 조치 없음\n")
        + (f"- **ALERT: {d['alert']}**\n" if d.get("alert") else "") + "".join(f"    {l[:300]}\n" for l in key))
    (W / "watch/last_report.txt").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    if "--once" in sys.argv:
        once(); sys.exit(0)
    log(f"\n# watch started {time.strftime('%Y-%m-%d %H:%M')} (every {EVERY} s)\n")
    while True:
        try:
            once()
        except Exception as e:
            log(f"\n## {time.strftime('%m-%d %H:%M')}\n- watch error: {type(e).__name__}: {str(e)[:300]}\n")
        time.sleep(EVERY)
