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
US, RIVAL = "jiseokkk", "yeonsong2"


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


def main():
    now = time.time()
    plan = read(os.path.join(R4, "plan.json"), {}) or {}
    feed = {"updated": int(now), "shop": "마을곳간", "market": market(now), "shelf": shelf(now),
            "journal": journal(now, plan), "tools": tools(), "unmet": unmet(now)}
    try:
        feed["overview"] = overview(now, plan)
    except Exception as e:                              # the other tabs must survive a bad overview
        feed["overview"] = {"error": f"{type(e).__name__}: {e}"}
    tmp = FEED + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(feed, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, FEED)
    return feed


if __name__ == "__main__":
    f = main()
    print(f"app/feed.json: {os.path.getsize(FEED):,} bytes; events {len(f['journal']['events'])}, "
          f"products {len(f['shelf']['products'])}, rivals {len(f['market'].get('rivals', []))}, tools {len(f['tools']['tools'])}")
