"""Last day (2026-12-14): stop refilling so no stock is left at 23:59. No restart, state only.
Run from week-12:  python3 backup/wind_down.py others   (every item but rice -> keep 0)
                   python3 backup/wind_down.py rice 2    (rice keep 2)
                   python3 backup/wind_down.py rice 0    (rice keep 0)
Undo: python3 backup/back_to_rules.py (then set 가자미 to 0 again by hand if wanted)."""
import json, os, sys, time
RICE = "G08f8a849"
p = "state/brief.json"
s = json.load(open(p, encoding="utf-8"))
for x in s["refill"]:
    if sys.argv[1] == "others" and x["sku"] != RICE:
        x["keep"] = 0
    if sys.argv[1] == "rice" and x["sku"] == RICE:
        x["keep"] = int(sys.argv[2])
open(p + ".own", "w", encoding="utf-8").write(json.dumps(s, ensure_ascii=False, indent=1))
os.replace(p + ".own", p)
print(time.strftime("%m-%d %H:%M"), sys.argv[1:], [(x["sku"], x["keep"]) for x in s["refill"] if x["keep"]], flush=True)
