#!/usr/bin/env python3
"""Did the regulars' 3% raise sales? All four periods side by side. Read-only.

    python analysis/discount_periods.py <cache dir with ledger.json>

Periods (server clock, KST):
  PRE  12-01 13:20 -> 12-03 00:26:42   no discount (after the 12-01 13:18 rice B-only / target 5 change)
  ON1  12-03 00:26:42 -> 12-04 21:48   shop_handler v20, regulars' 3% (owner message 49)
  OFF  12-04 21:48 -> 12-05 08:30:02   v21 = v19 contents (owner message 51)
  ON2  12-05 08:30:02 -> 12-06 00:06:16   v20 contents again (owner message 54), then v23/v24 with the same 3%
  OFF2 12-06 00:06:16 -> ledger end    v25, no discount (owner message 59)
A regular is a customer who had bought from us before the moment in question (the handler's own rule).
1. Per period: our units and cash left per hour, market units per hour (every settle in the public ledger, sealed
   ones included) and our share of them, units from regulars vs first-timers, distinct regulars buying per hour.
2. The same split by time of day (night 21:48-08:30, day 08:30-21:48), because OFF was a night.
3. Checkouts paid within 7 min (same buyer and SKU), regulars vs first-timers, and the difference in differences
   ON vs OFF/PRE with its standard error.
4. Discount given per day (plan price of the grade minus the price paid, regulars only).
Other changes inside the periods also move the numbers: egg/milk targets 12-02 20:48, eggs min_hours 03:01 12-05,
signature re-sign 18:19 12-05, 450g/된장 18:18 12-05, the stray-quote bug 08:30-16:43 12-05.
Made 12-06 00:20. OFF2 added 12-06 08:40 (also the pooled comparison and the OFF2 rows in part 3).
"""
import collections, json, math, re, sys, time

SKEW = 395
R4 = __file__.rsplit("/analysis/", 1)[0]
C = sys.argv[1].rstrip("/")
ts = lambda s: time.mktime(time.strptime(s, "%Y-%m-%d %H:%M:%S"))
L = [e for e in json.load(open(C + "/ledger.json", encoding="utf-8")) if e.get("round") == 4]
END = L[-1]["ts"] - SKEW
P = [("PRE", ts("2026-12-01 13:20:00"), ts("2026-12-03 00:26:42")), ("ON1", ts("2026-12-03 00:26:42"), ts("2026-12-04 21:48:00")),
     ("OFF", ts("2026-12-04 21:48:00"), ts("2026-12-05 08:30:02")), ("ON2", ts("2026-12-05 08:30:02"), ts("2026-12-06 00:06:16")),
     ("OFF2", ts("2026-12-06 00:06:16"), END)]
RX = re.compile(r"첨부한 결제서: (.+?) ([ABC])등급 ([\d,]+)크레딧")


def jl(path):
    out = []
    for x in open(path, encoding="utf-8"):
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


def night(t):
    hm = time.localtime(t).tm_hour * 60 + time.localtime(t).tm_min
    return hm >= 21 * 60 + 48 or hm < 8 * 60 + 30


plan = {k: v for k, v in json.load(open(R4 + "/plan.json", encoding="utf-8")).items() if isinstance(v, dict) and "short" in v}
short2sku = {v["short"]: k for k, v in plan.items()}
S = sorted(jl(R4 + "/logs/sales.jsonl"), key=lambda s: s["ts"])
first_buy = {}
for s in S:
    s["t"], s["b"] = s["ts"] - SKEW, s["ledger_data"].get("buyer")
    s["reg"] = s["b"] in first_buy
    first_buy.setdefault(s["b"], s["t"])
mkt = [e["ts"] - SKEW for e in L if e["kind"] == "settle"]
is_reg = lambda who, t: who in first_buy and first_buy[who] < t - 1

Q = []
by_b = collections.defaultdict(list)
for s in S:
    by_b[s["b"]].append(s)
for x in jl(R4 + "/logs/talk.jsonl"):
    m = RX.search(str(x.get("reply")))
    if not m or "owner" in str(x.get("from")):
        continue
    sku = short2sku.get(m.group(1).strip())
    paid = any(s["sku"] == sku and x["ts"] - 60 <= s["t"] <= x["ts"] + 420 for s in by_b.get(x["from"], []))
    Q.append((x["ts"], is_reg(x["from"], x["ts"]), paid))


def hours(a, b, part=None):
    if part is None:
        return (b - a) / 3600
    return sum(1 for t in range(int(a), int(b), 60) if night(t) == part) / 60


def block(a, b, part=None):
    inn = lambda t: a <= t < b and (part is None or night(t) == part)
    h = hours(a, b, part)
    W = [s for s in S if inn(s["t"])]
    m = sum(1 for t in mkt if inn(t))
    reg = [s for s in W if s["reg"]]
    q = [x for x in Q if inn(x[0])]
    rq, fq = [x for x in q if x[1]], [x for x in q if not x[1]]
    disc = 0
    for s in reg:
        pr = plan.get(s["sku"], {}).get("price", {}).get(s["ledger_data"].get("grade"))
        if pr and s["price"] < pr:
            disc += pr - s["price"]
    return dict(h=h, units=len(W) / max(h, .01), cash=sum(s["cash_left"] for s in W) / max(h, .01), mkt=m / max(h, .01),
                share=100 * len(W) / max(1, m), reg=len(reg) / max(h, .01), first=(len(W) - len(reg)) / max(h, .01),
                regs=len({s["b"] for s in reg}) / max(h, .01), rq=len(rq), rp=sum(x[2] for x in rq), fq=len(fq),
                fp=sum(x[2] for x in fq), disc=disc / max(h, .01) * 24, n=len(W))


fmt = lambda r: (f"| {r['h']:.1f} | {r['n']} | {r['units']:.1f} | {r['cash']:,.0f} | {r['mkt']:.0f} | {r['share']:.2f}% | "
                 f"{r['reg']:.1f} / {r['first']:.1f} | {r['regs']:.1f} | {r['rp']}/{r['rq']} {100 * r['rp'] / max(1, r['rq']):.0f}% | "
                 f"{r['fp']}/{r['fq']} {100 * r['fp'] / max(1, r['fq']):.0f}% | {r['disc']:,.0f} |")
head = ("| period | part | hours | units | units/h | cash left/h | market units/h | our share | regular / first-timer units/h | "
        "regulars buying/h | regulars' checkouts paid | first-timers' paid | discount/day |")
print(f"ledger to {time.strftime('%m-%d %H:%M', time.localtime(END))}\n\n## 1-2. per period, whole and by time of day\n")
print(head)
print("|---|---|---:|---:|---:|---:|---:|---:|---|---:|---|---|---:|")
R = {}
for name, a, b in P:
    for part, lab in [(None, "all"), (True, "night"), (False, "day")]:
        r = block(a, b, part)
        R[(name, lab)] = r
        if r["h"] > 0.5:
            print(f"| {name} | {lab} " + fmt(r))


def did(on, off):
    p = lambda k, n: (k / n if n else 0)
    rp1, rp0, fp1, fp0 = p(on["rp"], on["rq"]), p(off["rp"], off["rq"]), p(on["fp"], on["fq"]), p(off["fp"], off["fq"])
    v = lambda pp, n: pp * (1 - pp) / n if n else 0
    se = math.sqrt(v(rp1, on["rq"]) + v(rp0, off["rq"]) + v(fp1, on["fq"]) + v(fp0, off["fq"]))
    return 100 * ((rp1 - rp0) - (fp1 - fp0)), 100 * se, 100 * (rp1 - rp0), 100 * (fp1 - fp0)


print("\n## 3. paid share, difference in differences (regulars' change minus first-timers' change), points")
for on, off, part in [("ON1", "PRE", "all"), ("ON1", "OFF", "night"), ("ON2", "OFF", "all"), ("ON1", "OFF", "all"),
                      ("ON2", "PRE", "all"), ("ON1", "OFF2", "night"), ("ON2", "OFF2", "night"), ("ON2", "OFF2", "all")]:
    d, se, rr, ff = did(R[(on, part)], R[(off, part)])
    print(f"- {on} vs {off} ({part}): regulars {rr:+.1f}, first-timers {ff:+.1f}, DiD {d:+.1f} (SE {se:.1f})")
pool = lambda names: {k: sum(R[(n, "all")][k] for n in names) for k in ("rq", "rp", "fq", "fp")}
d, se, rr, ff = did(pool(["ON1", "ON2"]), pool(["PRE", "OFF", "OFF2"]))
on, off = pool(["ON1", "ON2"]), pool(["PRE", "OFF", "OFF2"])
print(f"- pooled ON1+ON2 vs PRE+OFF+OFF2: regulars {100 * on['rp'] / on['rq']:.1f}% vs {100 * off['rp'] / off['rq']:.1f}%, "
      f"first-timers {100 * on['fp'] / on['fq']:.1f}% vs {100 * off['fp'] / off['fq']:.1f}%, DiD {d:+.1f} (SE {se:.1f})")
rq_day = R[("ON2", "all")]["rq"] / R[("ON2", "all")]["h"] * 24
print(f"  regulars' checkouts a day (ON2): {rq_day:.0f}; DiD of +{d:.1f} pts = {rq_day * d / 100:.0f} extra sales a day")
