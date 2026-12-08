#!/usr/bin/env python3
"""Data feed for the owner's mini app (app/index.html). Added 2026-12-08 (user: "미니앱 좀 꾸며봐 ... 시장 모니터링이나
가게 일지 등 기능도 넣고").

    python3 harness/app_feed.py        # writes app/feed.json once (meta_harness.py runs it every 2 minutes)

The page can only read files under app/ (the kit serves them) and the Maroo RPC; the market API has no CORS. So this
file gathers what the harness and the agent already record into one JSON the page fetches:
  market   wallets and board ranks of the watched shops (harness/out/snapshots.jsonl), our wallet over 48 h,
           sales and buys per hour, the latest hourly report's summary and alerts
  shelf    plan.json (what the agent keeps and at what price) joined with the stock of the agent's last shop_ops_read
  journal  one timeline: sales (logs/sales.jsonl), buys (window_buyer results), owner messages (INTERVENTIONS.md),
           forges (logs/forge.jsonl), tool decisions (tool_lifecycle.jsonl), hourly reports; plus the agent's notes
  tools    the tool audit (harness/out/tool_audit.json)
  unmet    what customers asked for in the last 3 h and we did not have (unmet_requests.jsonl)
app/feed.json is in .gitignore: it is generated, and it is served only by the app (local, or behind the access code).
It holds no key, claim code or access code.
"""
import collections, datetime, glob, json, os, re, time

R4 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(R4, "harness", "out")
FEED = os.path.join(R4, "app", "feed.json")
US, RIVAL = "jiseokkk", "yms979"   # 12-08 22:4x: yeonsong2 passed (it sent 5.06M away at 22:42); user: chase yms979


def jl(path, tail=None):
    try:
        with open(path, "rb") as f:
            if tail:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - tail))
                f.readline()
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except FileNotFoundError:
        return


def read(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f) if path.endswith(".json") else f.read()
    except (OSError, ValueError):
        return default


def section(md, title):
    """Bullet lines of one '## title' section of a markdown report."""
    m = re.search(r"^## " + re.escape(title) + r"\s*\n(.*?)(?=^## |\Z)", md or "", re.S | re.M)
    return [l[2:].strip() for l in (m.group(1).splitlines() if m else []) if l.startswith("- ")]


def market(now):
    snaps = [s for s in jl(os.path.join(OUT, "snapshots.jsonl")) if s.get("ts", 0) >= now - 49 * 3600]
    if not snaps:
        return {}
    last = snaps[-1]

    def at(t):
        return min(snaps, key=lambda s: abs(s["ts"] - t))
    hour_ago = at(now - 3600)
    midnight = time.mktime(datetime.date.fromtimestamp(now).timetuple())
    mid = at(midnight)
    rivals = []
    for name, w in (last.get("wallet") or {}).items():
        if w is None:
            continue
        rivals.append({"name": name, "wallet": w, "board": (last.get("board") or {}).get(name),
                       "d1h": w - (hour_ago.get("wallet") or {}).get(name, w),
                       "dmid": w - (mid.get("wallet") or {}).get(name, w), "us": name == US})
    rivals.sort(key=lambda r: -r["wallet"])
    series = {n: [[s["ts"], (s.get("wallet") or {}).get(n)] for s in snaps if (s.get("wallet") or {}).get(n) is not None]
              for n in (US, RIVAL)}
    hours = collections.OrderedDict()
    for s in snaps:
        if s["ts"] < now - 24 * 3600:
            continue
        h = int(s["ts"] // 3600 * 3600)
        b = hours.setdefault(h, {"hour": h, "sales": 0, "buys": 0, "buy_cost": 0, "wallet": None})
        b["sales"] += s.get("sales") or 0
        b["buys"] += s.get("buys") or 0
        b["buy_cost"] += s.get("buy_cost") or 0
        b["wallet"] = (s.get("wallet") or {}).get(US, b["wallet"])
    md = read(os.path.join(OUT, "latest.md"), "")
    head = re.search(r"^# (.+)$", md, re.M)
    return {"rivals": rivals, "board_top": last.get("board_top") or [], "series": series,
            "rival": RIVAL, "hourly": list(hours.values()), "snapshot_ts": last["ts"],
            "stock_units": last.get("stock_units"), "rice_shelf": last.get("rice_shelf"),
            "report": {"title": head.group(1) if head else "", "summary": section(md, "요약"),
                       "alerts": section(md, "알림")}}


def shelf(now):
    plan = read(os.path.join(R4, "plan.json"), {}) or {}
    stock, seen = [], None
    for e in jl(os.path.join(R4, "logs", "react.jsonl"), tail=3_000_000):
        if e.get("action") == "shop_ops_read" and str(e.get("observation", "")).startswith('{"ok": true'):
            try:
                stock = json.loads(e["observation"])["result"].get("stock") or []
                seen = e["ts"]
            except (ValueError, KeyError, TypeError):
                pass
    by = collections.defaultdict(list)
    for u in stock:
        by[u.get("sku")].append(u)
    rows = []
    for sku, p in plan.items():
        if not isinstance(p, dict):
            continue
        units = by.pop(sku, [])
        rows.append({"sku": sku, "short": p.get("short") or p.get("name", sku)[:20], "target": p.get("target", 0),
                     "price": p.get("price") or {}, "buy": p.get("buy") or [], "min_hours": p.get("min_hours") or 0,
                     "kind": p.get("kind"), "units": [{"grade": u.get("grade"), "hours_left": u.get("hours_left")}
                                                       for u in sorted(units, key=lambda u: (u.get("grade") or "Z"))]})
    for sku, units in by.items():                        # old stock that is not in the plan any more
        rows.append({"sku": sku, "short": sku, "target": 0, "price": {}, "buy": [], "min_hours": 0, "kind": None,
                     "units": [{"grade": u.get("grade"), "hours_left": u.get("hours_left")} for u in units]})
    rows.sort(key=lambda r: (-(r["target"] or 0), -len(r["units"]), r["short"]))
    return {"products": rows, "stock_seen": seen}


def journal(now, plan):
    short = {k: v.get("short") for k, v in plan.items() if isinstance(v, dict)}
    ev = []
    for s in jl(os.path.join(R4, "logs", "sales.jsonl"), tail=400_000):
        t = s.get("ts") or 0
        if t >= now - 36 * 3600:
            left = s.get("cash_left")
            ev.append({"ts": t, "kind": "sale", "title": short.get(s.get("sku")) or str(s.get("name") or "")[:24],
                       "detail": f"{s.get('price', 0):,} credits" + (f" · 남은 돈 {round(left):,}" if isinstance(left, (int, float)) else "")})
    for e in jl(os.path.join(R4, "logs", "react.jsonl"), tail=6_000_000):
        if e.get("ts", 0) < now - 36 * 3600:
            continue
        if e.get("action") == "window_buyer":
            try:
                res = json.loads(e["observation"])["result"]
            except (ValueError, KeyError, TypeError):
                continue
            for b in res.get("bought") or []:
                h = b.get("hours_left")
                ev.append({"ts": e["ts"], "kind": "buy", "title": f"{b.get('short') or short.get(b.get('sku'), b.get('sku'))} {b.get('grade', '')}",
                           "detail": f"원가 {round(b.get('cost') or 0):,}" + (f" · {h:.0f}시간 남음" if isinstance(h, (int, float)) else "")})
    for line in (read(os.path.join(R4, "INTERVENTIONS.md"), "") or "").splitlines():
        m = re.match(r"^\| (\d{1,2}):(\d{2}) \((\d{2})-(\d{2})\) \| (.+?) \| (.*) \|\s*$", line)
        if not m:
            continue
        t = time.mktime((2026, int(m.group(3)), int(m.group(4)), int(m.group(1)), int(m.group(2)), 0, 0, 0, -1))
        if t < now - 7 * 86400:
            continue
        change = m.group(5)
        num = re.search(r"Owner messages? ([\d\-]+)", change)
        ev.append({"ts": t, "kind": "owner", "title": f"사장 메시지 {num.group(1)}" if num else "사람의 개입",
                   "detail": re.sub(r"\s*\(agent-market/owner-msgs/[^)]*\)", "", change)[:260]})
    for f in jl(os.path.join(R4, "logs", "forge.jsonl")):
        if f.get("ts", 0) >= now - 7 * 86400:
            ev.append({"ts": f["ts"], "kind": "tool", "title": f"{f.get('tool')} v{f.get('version')} " + ("제작" if f.get("passed") else "시험 실패"),
                       "detail": str(f.get("error") or "")[:160]})
    for d in jl(os.path.join(R4, "tool_lifecycle.jsonl")):
        label = {"retired": "은퇴", "kept": "유지", "repaired": "수리", "waiting": "사장 대기", "failed": "실패"}.get(d.get("decision"), d.get("decision"))
        ev.append({"ts": d.get("ts", 0), "kind": "tool", "title": f"{d.get('tool')} {label}", "detail": str(d.get("note") or "")[:200]})
    for p in sorted(glob.glob(os.path.join(OUT, "reports", "report-*.md")))[-30:]:
        m = re.search(r"report-(\d{2})(\d{2})-(\d{2})\.md$", p)
        if not m:
            continue
        t = time.mktime((2026, int(m.group(1)), int(m.group(2)), int(m.group(3)), 5, 0, 0, 0, -1))
        if t >= now - 36 * 3600:
            bullets = section(read(p, ""), "요약")
            ev.append({"ts": t, "kind": "report", "title": f"{m.group(3)}시 보고서", "detail": " ".join(bullets[:3])[:300]})
    ev.sort(key=lambda e: -e["ts"])
    cap, kept = {"sale": 120, "buy": 100, "owner": 60, "tool": 60, "report": 30}, collections.Counter()
    ev = [e for e in ev if kept.update([e["kind"]]) or kept[e["kind"]] <= cap.get(e["kind"], 50)]
    notes = [l.strip() for l in (read(os.path.join(R4, "notes.md"), "") or "").splitlines() if l.strip()][-14:]
    return {"events": ev, "notes": notes[::-1]}


def tools():
    a = read(os.path.join(OUT, "tool_audit.json"), {}) or {}
    rows = [{k: t.get(k) for k in ("tool", "version", "retired", "calls_24h", "fails_24h", "idle_hours", "wallet",
                                   "probation", "description")} for t in a.get("tools", [])]
    for r in rows:
        r["description"] = str(r.get("description") or "")[:120]
    return {"generated_at": a.get("generated_at"), "tools": rows,
            "tickets": [{k: t.get(k) for k in ("id", "kind", "tool", "owner_approval", "reason", "decision")}
                        for t in a.get("tickets", [])],
            "lifecycle": a.get("lifecycle", [])[-12:][::-1], "recent_forges": a.get("recent_forges", [])[::-1]}


def unmet(now):
    words, who = collections.Counter(), collections.defaultdict(set)
    for r in jl(os.path.join(R4, "unmet_requests.jsonl"), tail=300_000):
        t = r.get("at") or r.get("ts") or 0
        if not isinstance(t, (int, float)) or t < now - 3 * 3600 or "owner-test" in str(r.get("from") or ""):
            continue
        w = r.get("word")
        if w:
            words[w] += 1
            who[w].add(r.get("from"))
    return [{"word": w, "count": n, "customers": len(who[w])} for w, n in words.most_common(8)]


def overview(now, plan):
    """The 요약 tab (added 12-08 19:5x, user: "좀 더 가독성 ... 실질적으로 필요한 기능, 그래프 등 활용해서"):
    gap to the rival since recording began, today's margin by product, sales per clock hour today vs yesterday,
    the rice shelf over 24 h, and the harness alerts of the last 24 h."""
    midnight = time.mktime(datetime.date.fromtimestamp(now).timetuple())
    out = {"rival": RIVAL, "midnight": int(midnight)}
    # gap and our wallet since the wallet recorder started (analysis/wallet_watch-1206.jsonl, every 10 min)
    gap, ours, last_hour = [], [], None
    for r in jl(os.path.join(R4, "analysis", "wallet_watch-1206.jsonl")):
        w = r.get("wallet") or {}
        if US not in w or RIVAL not in w:
            continue
        hk = int(r["ts"] // 1800)                      # one point per half hour keeps the feed small
        if hk == last_hour:
            gap[-1], ours[-1] = [r["ts"], w[RIVAL] - w[US]], [r["ts"], w[US]]
            continue
        last_hour = hk
        gap.append([r["ts"], w[RIVAL] - w[US]])
        ours.append([r["ts"], w[US]])
    out["gap"], out["wallet"] = gap, ours
    at = lambda series, t: min(series, key=lambda p: abs(p[0] - t))[1] if series else None
    out["gap_mid"], out["wallet_mid"] = at(gap, midnight), at(ours, midnight)
    # sales per clock hour, today and yesterday (harness snapshots: sales since the previous snapshot)
    today, yday = [0] * 24, [0] * 24
    rice, stock = [], {}
    for s in jl(os.path.join(OUT, "snapshots.jsonl")):
        t = s.get("ts", 0)
        if t >= midnight:
            today[datetime.datetime.fromtimestamp(t).hour] += s.get("sales") or 0
        elif t >= midnight - 86400:
            yday[datetime.datetime.fromtimestamp(t).hour] += s.get("sales") or 0
        if t >= now - 24 * 3600 and s.get("rice_shelf") is not None:
            rice.append([t, s["rice_shelf"]])
        stock = s.get("ops") or stock
    out["hours_today"], out["hours_yday"], out["now_hour"] = today, yday, datetime.datetime.fromtimestamp(now).hour
    rp = plan.get("G08f8a849") or {}
    out["rice"], out["rice_target"] = rice, rp.get("target")
    out["stock"] = {"units": stock.get("stock_units"), "value": stock.get("stock_value")}
    # today's margin by product (logs/sales.jsonl: market time = server + 395 s; lags the ledger a little)
    short = {k: (v.get("short") or k) for k, v in plan.items() if isinstance(v, dict)}
    prod = collections.defaultdict(lambda: [0, 0, 0])
    for s in jl(os.path.join(R4, "logs", "sales.jsonl"), tail=2_000_000):
        if (s.get("ts") or 0) - 395 < midnight:
            continue
        p = prod[short.get(s.get("sku"), s.get("sku"))]
        p[0] += 1; p[1] += s.get("price") or 0
        p[2] += (s.get("price") or 0) - (s.get("unit_cost") or 0) - (s.get("shop_fee") or 0)
    out["products"] = [{"name": k, "sold": v[0], "revenue": v[1], "margin": round(v[2])}
                       for k, v in sorted(prod.items(), key=lambda kv: -kv[1][2])]
    # alerts of the last 24 h and when the agent last moved
    alerts = []
    for line in (read(os.path.join(OUT, "alerts.log"), "") or "").splitlines():
        m = re.match(r"(\d\d)-(\d\d) (\d\d):(\d\d) (.*)", line)
        if not m:
            continue
        t = time.mktime(time.strptime(f"{datetime.date.fromtimestamp(now).year}-{m.group(1)}-{m.group(2)} {m.group(3)}:{m.group(4)}", "%Y-%m-%d %H:%M"))
        if t >= now - 24 * 3600:
            alerts.append({"ts": int(t), "text": m.group(5).replace("ALERT ", "")})
    out["alerts"] = alerts[-8:][::-1]
    try:
        out["agent_seen"] = int(os.path.getmtime(os.path.join(R4, "logs", "react.jsonl")))
    except OSError:
        out["agent_seen"] = None
    return out


# ---- owner insights (12-08 evening, user: "너가 샵 owner라고 생각하고 어떤 기능 혹은 그래프가 있어야 시장 파악 및 샵
# 파악에 도움이 될지 생각해서 넣어줘"). Market numbers come from the public ledger: 4 of 10 settles are sealed (shop only,
# no item or price), so prices and items are from the open 6 of 10, while counts per shop include the sealed ones.
CACHE = os.path.expanduser("~/Desktop/han/agent-market/harness-cache/ledger.json")
US_NAME = "jiseokkk"


def _ledger_rows(ledger, since):
    """(rows since `since`, url -> shop name). The harness passes its in-memory ledger (last 80 h); run alone, the cache."""
    if ledger is not None:
        return [r for r in ledger.rows if r.get("ts", 0) >= since], dict(ledger.u2n)
    rows = read(CACHE, []) or []
    u2n = {r["data"]["url"].rstrip("/"): r["data"]["name"] for r in rows
           if r.get("kind") == "join" and r["data"].get("role") == "shop" and r["data"].get("url")}
    return [r for r in rows if r.get("ts", 0) >= since], u2n


def _q(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return round(xs[lo] + (xs[hi] - xs[lo]) * (k - lo))


def _buyer(s):
    d = s.get("ledger_data") or {}
    if d.get("buyer"):
        return d["buyer"]
    sd = d.get("sealed_detail")
    for e in (sd if isinstance(sd, list) else [sd] if sd else []):
        if isinstance(e, dict):
            for k in ("data", "details", "payload"):
                if isinstance(e.get(k), dict) and e[k].get("buyer"):
                    return e[k]["buyer"]
            if e.get("buyer"):
                return e["buyer"]
    return None


def insights(now, plan, ledger=None):
    day = now - 86400
    prods = {k: v for k, v in plan.items() if isinstance(v, dict)}
    short = {k: v.get("short") or k for k, v in prods.items()}
    rows, u2n = _ledger_rows(ledger, day)
    shop_of = lambda d: u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
    settles = [r for r in rows if r.get("kind") == "settle"]
    sales = [s for s in jl(os.path.join(R4, "logs", "sales.jsonl"))]
    ours24 = [s for s in sales if (s.get("ts") or 0) >= day]

    # 1. market sales per hour and our part (all settles; sealed ones still name the shop)
    hours = collections.OrderedDict((int((now // 3600 - 23 + i) * 3600), {"market": 0, "ours": 0}) for i in range(24))
    for r in settles:
        h = int(r["ts"] // 3600 * 3600)
        if h in hours:
            hours[h]["market"] += 1
            hours[h]["ours"] += shop_of(r["data"]) == US_NAME
    market_hourly = [{"hour": h, **v} for h, v in hours.items()]

    # 2. our products against the market's open prices (24 h)
    by_sku = collections.defaultdict(list)
    shops_by_sku = collections.defaultdict(set)
    names = {}
    for r in settles:
        d = r["data"]
        if d.get("sealed") or not d.get("sku") or not isinstance(d.get("amount"), (int, float)):
            continue
        by_sku[d["sku"]].append(d["amount"])
        shops_by_sku[d["sku"]].add(shop_of(d))
        names.setdefault(d["sku"], d.get("name") or d["sku"])
    our_prices = collections.defaultdict(list)
    for s in ours24:
        if isinstance(s.get("price"), (int, float)):
            our_prices[s.get("sku")].append(s["price"])
    position = []
    for sku, p in prods.items():
        if not (p.get("target") or our_prices.get(sku)):
            continue
        xs = by_sku.get(sku, [])
        mine = our_prices.get(sku, [])
        others = len(shops_by_sku.get(sku, set()) - {US_NAME})
        position.append({"sku": sku, "short": short[sku], "market_n": len(xs), "shops": others,
                         "min": min(xs) if xs else None, "p25": _q(xs, .25), "med": _q(xs, .5), "p75": _q(xs, .75),
                         "max": max(xs) if xs else None, "ours_n": len(mine),
                         "ours_avg": round(sum(mine) / len(mine)) if mine else None, "price": p.get("price") or {}})
    position.sort(key=lambda x: -(x["market_n"] + x["ours_n"]))

    # 3. what sells in the market (open settles, 24 h)
    top = sorted(by_sku.items(), key=lambda kv: -len(kv[1]))[:12]
    market_top = [{"sku": sku, "name": short.get(sku) or re.sub(r"\s+", " ", str(names.get(sku)))[:26], "units": len(xs),
                   "med": _q(xs, .5), "shops": len(shops_by_sku[sku]), "carried": bool(prods.get(sku, {}).get("target")),
                   "ours_n": len(our_prices.get(sku, []))} for sku, xs in top]
    open_n = sum(len(v) for v in by_sku.values())

    # 4. stock about to lose a grade (food: A while 80 % of the shelf life is left, B down to 45 %, then C)
    stock, seen = [], None
    for e in jl(os.path.join(R4, "logs", "react.jsonl"), tail=3_000_000):
        if e.get("action") == "shop_ops_read" and str(e.get("observation", "")).startswith('{"ok": true'):
            try:
                stock, seen = json.loads(e["observation"])["result"].get("stock") or [], e["ts"]
            except (ValueError, KeyError, TypeError):
                pass
    risk = []
    for u in stock:
        p = prods.get(u.get("sku"), {})
        life, h, g = p.get("shelf_hours") or 0, u.get("hours_left"), u.get("grade")
        if not life or h is None or p.get("kind") == "goods" or life > 720 and g != "C":
            continue
        h = h - (now - seen) / 3600 if seen else h            # the stock read may be a few minutes old
        to, nxt = {"A": (h - .8 * life, "B"), "B": (h - .45 * life, "C"), "C": (h, "폐기")}.get(g, (None, None))
        if to is None or to > 24:
            continue
        pr = p.get("price") or {}
        risk.append({"sku": u["sku"], "short": short.get(u["sku"], u["sku"]), "grade": g, "next": nxt,
                     "hours": round(max(0, to), 1), "price_now": pr.get(g), "price_next": pr.get(nxt) if nxt != "폐기" else 0,
                     "cost": u.get("cost")})
    risk.sort(key=lambda x: x["hours"])

    # 5. buying: what the buyer bought and why it passed quotes (24 h; a quote re-asked in one window counts once)
    buy = collections.defaultdict(lambda: {"bought": 0, "spent": 0, "declined": collections.Counter()})
    seen_q = set()
    for e in jl(os.path.join(R4, "logs", "react.jsonl"), tail=8_000_000):
        if e.get("action") != "window_buyer" or e.get("ts", 0) < day:
            continue
        try:
            res = json.loads(e["observation"])["result"]
        except (ValueError, KeyError, TypeError):
            continue
        for b in res.get("bought") or []:
            buy[b.get("sku")]["bought"] += 1
            buy[b.get("sku")]["spent"] += round(b.get("cost") or 0)
        for d in res.get("declined") or []:
            key = (d.get("sku"), d.get("grade"), d.get("cost"), round(d.get("hours_left") or 0), int(e["ts"] // 600))
            if key in seen_q:
                continue
            seen_q.add(key)
            buy[d.get("sku")]["declined"][d.get("why") or "기타"] += 1
    buying = [{"sku": k, "short": short.get(k, k), "bought": v["bought"], "spent": v["spent"],
               "declined": dict(v["declined"].most_common())} for k, v in buy.items() if k]
    buying.sort(key=lambda x: -(x["bought"] + sum(x["declined"].values())))

    # 6. customers: the funnel, conversion per product, regulars
    talk = [t for t in jl(os.path.join(R4, "logs", "talk.jsonl"), tail=2_000_000) if (t.get("ts") or 0) >= day
            and "owner-test" not in str(t.get("from") or "")]
    quoted = collections.Counter()
    for t in talk:
        m = re.search(r"첨부한 결제서: (.+?) [ABC]등급", t.get("reply") or "")
        if m:
            quoted[m.group(1)] += 1
    stockout = collections.Counter()
    words = {w: k for k, p in prods.items() if p.get("target") for w in (p.get("words") or [])}
    for t in talk:
        for w in re.findall(r"^(.+?): 지금 없습니다", t.get("reply") or "", re.M):
            if w.strip() in words:
                stockout[words[w.strip()]] += 1
    paid = collections.Counter(s.get("sku") for s in ours24)
    conv = []
    for sku, p in prods.items():
        q, n = quoted.get(short[sku], 0), paid.get(sku, 0)
        if q or n or stockout.get(sku):
            conv.append({"sku": sku, "short": short[sku], "quoted": q, "paid": n, "stockout": stockout.get(sku, 0)})
    conv.sort(key=lambda x: -(x["quoted"] + x["paid"]))
    first = {}
    for s in sales:
        b = _buyer(s)
        if b and b not in first:
            first[b] = s.get("ts") or 0
    buyers24 = collections.Counter(_buyer(s) for s in ours24 if _buyer(s))
    returning = [b for b in buyers24 if first.get(b, now) < day]
    allb = collections.defaultdict(lambda: {"n": 0, "spent": 0, "last": 0, "skus": collections.Counter()})
    for s in sales:
        b = _buyer(s)
        if not b:
            continue
        a = allb[b]
        a["n"] += 1
        a["spent"] += s.get("price") or 0
        a["last"] = max(a["last"], s.get("ts") or 0)
        a["skus"][short.get(s.get("sku"), str(s.get("name") or "")[:12])] += 1
    regulars = sorted(allb.items(), key=lambda kv: -kv[1]["n"])[:10]
    customers = {"buyers_24h": len(buyers24), "returning_24h": len(returning),
                 "paid_by_returning_24h": sum(buyers24[b] for b in returning), "buyers_all": len(allb),
                 "repeat_all": sum(1 for v in allb.values() if v["n"] >= 2),
                 "top": [{"name": b, "n": v["n"], "spent": v["spent"], "last": v["last"],
                          "fav": v["skus"].most_common(1)[0][0] if v["skus"] else ""} for b, v in regulars]}
    funnel = {"messages": len(talk), "customers": len({t.get("from") for t in talk}),
              "quoted": sum(1 for t in talk if "첨부한 결제서" in (t.get("reply") or "")), "paid": len(ours24),
              "unmet": sum(1 for t in talk if "지금 없습니다" in (t.get("reply") or ""))}

    # 7. the last 7 days from our own sales
    daily = collections.OrderedDict()
    for i in range(6, -1, -1):
        d0 = time.mktime(datetime.date.fromtimestamp(now - i * 86400).timetuple())
        daily[d0] = {"day": d0, "sales": 0, "revenue": 0, "margin": 0}
    for s in sales:
        d0 = time.mktime(datetime.date.fromtimestamp(s.get("ts") or 0).timetuple())
        if d0 in daily:
            daily[d0]["sales"] += 1
            daily[d0]["revenue"] += s.get("price") or 0
            daily[d0]["margin"] += round(s.get("cash_left") or 0)

    return {"market_hourly": market_hourly, "market_settles_24h": len(settles), "open_settles_24h": open_n,
            "price_position": position[:14], "market_top": market_top, "grade_risk": risk[:20], "stock_seen": seen,
            "buying": buying, "funnel": funnel, "conversion": conv, "customers": customers, "daily": list(daily.values())}


# ---- grocery wallets (12-08 night, user: "지갑 top 5 정도 비교할 수 있도록 식료품 가게만"). A grocery shop is one whose
# supply buys of the last 72 h are mostly food (catalog kind), which leaves out the furniture and appliance shop. The
# wallet history comes from the harness snapshots (its watched shops); every 30 min all shops' wallets are read once so
# that a grocery shop outside the watched list that enters the top 5 is still shown (with no history before then).
KINDS = os.path.join(OUT, "catalog_kinds.json")
ALLW = os.path.join(OUT, "grocery_all.json")
MARKET = "https://market.ourolabs.ai"
RPC = "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0"}


def _get(path):
    import urllib.request
    return json.load(urllib.request.urlopen(urllib.request.Request(MARKET + path, headers=UA), timeout=60))


def _balance(addr):
    import urllib.request
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [addr, "latest"]}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    return round(int(json.load(urllib.request.urlopen(req, timeout=20))["result"], 16) / 1e15)


def grocery(now, ledger=None, top=5):
    kinds = read(KINDS, None)
    if not kinds or now - kinds.get("ts", 0) > 86400:
        kinds = {"ts": now, "kind": {i["sku"]: i.get("kind") for i in _get("/api/catalog")}}
        json.dump(kinds, open(KINDS, "w"))
    rows, u2n = _ledger_rows(ledger, now - 72 * 3600)
    food, goods = collections.Counter(), collections.Counter()
    for r in rows:
        if r.get("kind") == "supply":
            d = r["data"]
            n = u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
            (food if kinds["kind"].get(d.get("sku")) == "food" else goods)[n] += d.get("qty") or 1
    is_grocery = lambda n: food[n] >= 5 and food[n] >= 2 * goods[n]
    allw = read(ALLW, None)
    if not allw or now - allw.get("ts", 0) > 1800:      # every shop's wallet, at most every 30 min (about 40 RPC calls)
        w = {}
        for sh in _get("/api/shops").get("shops", []):
            try:
                w[sh["name"]] = _balance(sh["pubkey"])
            except Exception:
                pass
        allw = {"ts": now, "wallet": w}
        json.dump(allw, open(ALLW, "w"), ensure_ascii=False)
    snaps = [s for s in jl(os.path.join(OUT, "snapshots.jsonl")) if s.get("ts", 0) >= now - 49 * 3600]
    latest = dict(allw["wallet"])
    if snaps:
        latest.update({k: v for k, v in (snaps[-1].get("wallet") or {}).items() if v is not None})
    ranked = sorted([n for n in latest if is_grocery(n)], key=lambda n: -latest[n])
    names = ranked[:top]
    if US_NAME not in names and US_NAME in latest:
        names = names[:top - 1] + [US_NAME]
    series = {n: [[s["ts"], (s.get("wallet") or {}).get(n)] for s in snaps if (s.get("wallet") or {}).get(n) is not None]
              for n in names}
    for n in names:                                       # no snapshot history: one point, the current wallet
        if not series[n]:
            series[n] = [[allw["ts"], latest[n]]]
    excluded = sorted([n for n in latest if not is_grocery(n) and latest[n] > (latest.get(names[-1], 0) if names else 0)],
                      key=lambda n: -latest[n])
    return {"names": names, "series": series, "wallet": {n: latest[n] for n in names},
            "rank": {n: ranked.index(n) + 1 for n in names if n in ranked}, "grocery_count": len(ranked),
            "excluded": excluded[:3], "all_ts": allw["ts"],
            "no_history": [n for n in names if len(series[n]) <= 1]}


def main(ledger=None):
    now = time.time()
    plan = read(os.path.join(R4, "plan.json"), {}) or {}
    feed = {"updated": int(now), "shop": "마을곳간", "market": market(now), "shelf": shelf(now),
            "journal": journal(now, plan), "tools": tools(), "unmet": unmet(now)}
    try:
        feed["overview"] = overview(now, plan)
    except Exception as e:                              # the other tabs must survive a bad overview
        feed["overview"] = {"error": f"{type(e).__name__}: {e}"}
    try:
        feed["market"]["grocery"] = grocery(now, ledger)
    except Exception as e:                              # the old two-line chart stays when this fails
        feed["market"]["grocery"] = {"error": f"{type(e).__name__}: {e}"}
    try:
        feed["insights"] = insights(now, plan, ledger)
    except Exception as e:                              # same: a bad insight never takes the other tabs down
        feed["insights"] = {"error": f"{type(e).__name__}: {e}"}
    tmp = FEED + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(feed, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, FEED)
    return feed


if __name__ == "__main__":
    f = main()
    print(f"app/feed.json: {os.path.getsize(FEED):,} bytes; events {len(f['journal']['events'])}, "
          f"products {len(f['shelf']['products'])}, rivals {len(f['market'].get('rivals', []))}, tools {len(f['tools']['tools'])}")
