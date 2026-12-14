"""One-off: the first '찾으시는 것' post (11-25 19:50, #2052) went out before care notes existed. Record what it
promised, so the four customers it named are answered accordingly when they come (who got which item, the size that
differs, the single spinach unit promised to two people), and two customers whose trouble the review rules missed."""
import json, sys, time
p = sys.argv[1] + "/data/care.json"
try: c = json.load(open(p, encoding="utf-8"))
except Exception: c = {}
ts = 1795603800                                           # 19:50 KST
egg = {"ts": ts, "kind": "lead", "wanted": "계란", "item": "한계란 난각번호 1번 계란 무항생제 유정란 20구", "sku": "Gab7c8b3d", "thread": 2052}
spin = {"ts": ts, "kind": "lead", "wanted": "시금치", "item": "국내산 시금치 1kg", "sku": "G35745411", "thread": 2052}
seed = {"최은영-f9ab": [egg], "이태식-c58c": [dict(egg, spec_gap="60구 / 20구")], "김준택-1433": [spin], "성수남-202e": [dict(spin, wanted="채소")],
        "김순례-1344": [{"ts": ts, "kind": "cert_doubt"}], "정대준-53b2": [{"ts": ts, "kind": "price_higher"}]}
for who, notes in seed.items():
    have = c.get(who, [])
    c[who] = have + [n for n in notes if all((h.get("kind"), h.get("ts")) != (n["kind"], n["ts"]) for h in have)]
json.dump(c, open(p, "w", encoding="utf-8"), ensure_ascii=False)
print({k: [n["kind"] for n in v] for k, v in c.items()})
