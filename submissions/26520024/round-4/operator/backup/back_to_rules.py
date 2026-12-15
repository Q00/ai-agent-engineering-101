"""Back to the rules-only way of 2026-12-10 15:00 (before both trials). No restart needed.
Run from week-12:  python3 backup/back_to_rules.py
It changes only: the two switches, the refill list, the overseer's notes, and the unsent refill_check request."""
import json, os
p = "state/brief.json"
s = json.load(open(p, encoding="utf-8"))
s["ask_strategist"] = {"on": False, "after": 3, "day_max": 3}
keep = {"G08f8a849": 4, "G180066f2": 2, "G02f9f99c": 2, "G045659e8": 2, "G6e208aec": 2}   # tissue stays off (two losses)
for x in s["refill"]:
    x["keep"] = keep.get(x["sku"], 0)
o = s["overseer"]
old = json.load(open("backup/addenda.20261210-1620.json", encoding="utf-8"))
o["addenda"] = [old[i] if a.startswith(("Owner trial", "Rice is bought by the refill pilot only")) else a
                for i, a in enumerate(o["addenda"])] if len(o["addenda"]) == len(old) else old
o["queue"] = [q for q in o["queue"] if q.get("name") != "refill_check"]
open(p + ".own", "w", encoding="utf-8").write(json.dumps(s, ensure_ascii=False, indent=1))
os.replace(p + ".own", p)
print("rules only:", [(x["sku"], x["keep"]) for x in s["refill"] if x["keep"]])
