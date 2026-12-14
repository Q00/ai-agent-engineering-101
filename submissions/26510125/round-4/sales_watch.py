"""Keeps logs/sales.jsonl: every settle on the public ledger whose shop is one of this agent's tunnel URLs (the kit's
log lists every URL it joined with). The kit itself does not see a sale: the customer pays the market directly.
    setsid nohup python sales_watch.py > logs/sales_watch.out 2>&1 &      (polls every 10 min; dedupes by order id)
"""
import json, re, time, urllib.request
from pathlib import Path

OUT, KIT = Path("logs/sales.jsonl"), Path("logs/agent-kit.log")   # agent-kit.log persists across restarts; kit.out is reset by run_r4.sh


def my_urls():
    return set(re.findall(r"shop joined as yeonsong2 at (https://\S+?)[,\s]", KIT.read_text(encoding="utf-8", errors="ignore")))


def seen():
    try:
        return {json.loads(l)["order"] for l in OUT.read_text(encoding="utf-8").splitlines() if l.strip()}
    except OSError:
        return set()


while True:
    try:
        urls, done = my_urls(), seen()
        led = json.load(urllib.request.urlopen("https://market.ourolabs.ai/api/ledger?after=-500", timeout=20))
        new = [e for e in led if e.get("kind") == "settle" and e["data"].get("shop") in urls and e["data"].get("order") not in done]
        with OUT.open("a", encoding="utf-8") as f:
            for e in sorted(new, key=lambda e: e.get("ts", 0)):
                d = e["data"]
                f.write(json.dumps({"ts": e.get("ts"), "when": time.strftime("%Y-%m-%d %H:%M", time.localtime(e.get("ts", 0))), "order": d.get("order"),
                                    "buyer": d.get("buyer"), "sku": d.get("sku"), "name": d.get("name"), "amount": d.get("amount"),
                                    "grade": d.get("grade"), "ledger": e.get("seq")}, ensure_ascii=False) + "\n")
        if new:
            print(time.strftime("%H:%M"), "new sales:", len(new), flush=True)
    except Exception as ex:
        print(time.strftime("%H:%M"), "error:", type(ex).__name__, str(ex)[:80], flush=True)
    time.sleep(600)
