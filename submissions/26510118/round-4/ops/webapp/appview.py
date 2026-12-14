#!/usr/bin/env python3
"""Copies an allowlist of the shop's records for the owner web app (2026-12-14).

Runs as root once a minute (kiro-appview.timer). It reads only the files named below and writes only
  - A/app-data/view_*.json  (owner agent, 0640): the page reads them with miniapp.load("view_...")
  - /home/kiroai/work/ctx/* (owner kiroai, 0640): what Claude (claude -p as kiroai) may read
Nothing here touches keys, .kit/, the policy file or the tools. A file that is missing gives an empty view.
"""
import json
import os
import pwd
import time
import urllib.request
from pathlib import Path

A = Path("/home/agent/round4/submissions/26510118/round-4")
APPDATA = A / "app-data"
CTX = Path("/home/kiroai/work/ctx")
BOARD = Path("/var/lib/kiro/board/board.jsonl")
FULL_CATALOG = Path("/var/lib/kiro-webapp/catalog.json")
CATALOG_URL = "https://market.ourolabs.ai/api/catalog"
SHOP = "Kiro Select 가구·가전"


def read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def tail(p, n, maxbytes=600_000):
    """The last n JSON lines of a .jsonl file (bad lines skipped)."""
    try:
        with open(p, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - maxbytes))
            lines = f.read().decode("utf-8", "replace").splitlines()[1 if size > maxbytes else 0:]
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out[-n:]


def owner(name):
    pw = pwd.getpwnam(name)
    return pw.pw_uid, pw.pw_gid


def write(path, body, who):
    """Atomic write; skips when the bytes are unchanged (so mtimes mean something)."""
    path = Path(path)
    data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
    try:
        if path.read_bytes() == data:
            return
    except OSError:
        pass
    uid, gid = owner(who)
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_bytes(data)
    os.chown(tmp, uid, gid)
    os.chmod(tmp, 0o640)
    os.replace(tmp, path)


def ensure_dir(path, who):
    path.mkdir(exist_ok=True)
    uid, gid = owner(who)
    os.chown(path, uid, gid)
    os.chmod(path, 0o750)


def latest_proposals(rows):
    """proposals.jsonl is append-only: a later line with the same id is the newer state."""
    by = {}
    for r in rows:
        if isinstance(r, dict) and r.get("id"):
            by[r["id"]] = r
    items = sorted(by.values(), key=lambda r: r.get("decided_at") or r.get("at") or 0, reverse=True)
    return {"items": items[:40], "pending": [r for r in items if r.get("status") == "pending"]}


def cash_board(lines):
    """The last board line, plus our cash and cash rank over the last 12 hours."""
    if not lines:
        return {}
    last = lines[-1]

    def rank_of(line):
        shops = line.get("shops") or {}
        order = sorted(shops, key=lambda s: -(shops[s].get("wallet") or 0))
        return (order.index(SHOP) + 1 if SHOP in order else None), order

    r, order = rank_of(last)
    shops = last.get("shops") or {}
    hist = []
    for line in lines[-72:]:
        s = (line.get("shops") or {}).get(SHOP) or {}
        hist.append({"ts": line.get("ts"), "kst": line.get("kst"), "wallet": s.get("wallet"), "cash_rank": rank_of(line)[0]})
    return {"ts": last.get("ts"), "kst": last.get("kst"), "dashboard_rank": last.get("our_rank"), "cash_rank": r,
            "shops_compared": len(shops), "first": last.get("first"),
            "cash": [{"name": s, "wallet": shops[s].get("wallet"), "dashboard_rank": shops[s].get("rank"),
                      "stock_units": shops[s].get("stock_units"), "us": s == SHOP} for s in order],
            "history": hist}


def catalog():
    """The market's public catalog (names, categories, list prices), fetched at most every 6 hours."""
    cache = FULL_CATALOG
    try:
        fresh = time.time() - cache.stat().st_mtime < 6 * 3600
    except OSError:
        fresh = False
    if not fresh:
        try:
            with urllib.request.urlopen(CATALOG_URL, timeout=20) as r:
                body = r.read()
            if isinstance(json.loads(body), list):
                cache.parent.mkdir(exist_ok=True)
                cache.write_bytes(body)
        except Exception:
            pass
    data = read_json(cache)
    return data if isinstance(data, list) else []


SCOPE = ("가구/침구", "생활가전", "음향/영상/카메라", "컴퓨터/비디오게임", "냉방/난방/욕실")   # spec 1.1


def midnight():
    lt = time.localtime()                                   # the VM runs in KST
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))


def today_numbers(d):
    """Today's numbers straight from the shop's records, so the page does not wait for the 3-hour report."""
    t0 = midnight()
    sales = [r for r in tail(d / "customers.jsonl", 3000, 3_000_000) if (r.get("at") or 0) >= t0]
    checkouts = [r for r in tail(d / "checkouts.jsonl", 3000, 3_000_000) if (r.get("at") or 0) >= t0]
    stocked = [r for r in tail(d / "supply.jsonl", 2000, 2_000_000) if (r.get("at") or 0) >= t0 and r.get("state") == "stocked"]
    orders = [r for r in tail(d / "orders.jsonl", 3000, 3_000_000) if (r.get("at") or 0) >= t0]
    res, missed = {}, {}
    for o in orders:
        res[o.get("result") or "other"] = res.get(o.get("result") or "other", 0) + 1
        if o.get("result") == "no_stock":                     # what people asked for that we did not have
            for i in o.get("items") or []:
                w = str((i.get("word") if isinstance(i, dict) else i) or "").strip()[:20]
                if w:
                    missed[w] = missed.get(w, 0) + 1
    return {"at": int(time.time()), "since": int(t0),
            "sales": {"count": len(sales), "total": sum(int(r.get("price") or 0) for r in sales)},
            "checkouts": len(checkouts),
            "supply": {"count": len(stocked), "units": sum(len(r.get("units") or []) for r in stocked),
                       "paid": sum(int(r.get("total") or 0) for r in stocked),
                       "storage": sum(int((r.get("total") or 0) - (r.get("goods") or 0)) for r in stocked)},
            "orders": {"count": len(orders), "results": res},
            "missed": sorted(({"word": w, "asks": n} for w, n in missed.items()), key=lambda x: -x["asks"])[:8]}


START = {"day": "11-24", "wallet": 5_000_000}     # the money every shop opened with (Round 4, 11/24)


def jsonl(p):
    try:
        with open(p, encoding="utf-8") as f:
            out = []
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
            return out
    except OSError:
        return []


def home_numbers(d):
    """The home page: our money day by day since the start, what we hold now at cost, the totals and the records.
    Our own shop only; other shops' numbers are not copied."""
    kst = lambda t: time.strftime("%m-%d", time.localtime(t))
    pts = []
    for x in jsonl(BOARD):
        s = (x.get("shops") or {}).get(SHOP) or {}
        if isinstance(s.get("wallet"), int) and x.get("ts"):
            pts.append((x["ts"], s["wallet"], s.get("stock_units")))
    sales, checkouts, supply = jsonl(d / "customers.jsonl"), jsonl(d / "checkouts.jsonl"), jsonl(d / "supply.jsonl")
    days = {}
    for ts, w, _ in pts:
        days.setdefault(kst(ts), {})["wallet"] = w
    for r in sales:
        if r.get("at"):
            v = days.setdefault(kst(r["at"]), {})
            v["sales"] = v.get("sales", 0) + 1
            v["amount"] = v.get("amount", 0) + int(r.get("price") or 0)
    series = [{"day": k, **v} for k, v in sorted(days.items())]
    # what we hold now: units stocked since the sales log began that have no recorded sale, at what we paid for them
    log_from = min((r["at"] for r in sales if r.get("at")), default=None)
    sold_digest = {r.get("checkout_digest") for r in sales}
    sold = {c.get("unit") for c in checkouts if c.get("digest") in sold_digest}
    held, paid, units_in = [], 0, 0
    for r in supply:
        if r.get("state") != "stocked":
            continue
        us = r.get("units") or []
        paid += int(r.get("total") or 0)
        units_in += len(us)
        if us and log_from and (r.get("at") or 0) >= log_from:
            per = int((r.get("goods") or r.get("total") or 0) / len(us))
            held += [{"sku": r.get("sku"), "cost": per, "at": int(r["at"])} for u in us if u not in sold]
    # milestones: the first time our money crossed each 5 million mark
    marks, nxt = [], 10_000_000
    for ts, w, _ in pts:
        while w >= nxt:
            marks.append({"at": int(ts), "wallet": nxt})
            nxt += 5_000_000
    top = {}
    for r in sales:
        t = top.setdefault(r.get("sku"), {"sku": r.get("sku"), "name": r.get("item"), "count": 0, "amount": 0})
        t["count"] += 1
        t["amount"] += int(r.get("price") or 0)
    best = max((x for x in series if x.get("amount")), key=lambda x: x["amount"], default=None)
    peak = max(pts, key=lambda p: p[1], default=None)
    first_stock = min((r["at"] for r in supply if r.get("state") == "stocked" and r.get("at")), default=None)
    last = pts[-1] if pts else None
    return {"at": int(time.time()), "start": START, "series": series,
            "now": {"at": int(last[0]), "wallet": last[1], "units_board": last[2]} if last else None,
            "held": {"units": len(held), "cost": sum(h["cost"] for h in held), "since": int(log_from) if log_from else None,
                     "items": sorted(held, key=lambda h: -h["at"])[:40]},
            "totals": {"sales": len(sales), "amount": sum(int(r.get("price") or 0) for r in sales), "since": int(log_from) if log_from else None,
                       "supply_paid": paid, "supply_units": units_in},
            "marks": marks, "best_day": best, "peak": {"at": int(peak[0]), "wallet": peak[1]} if peak else None,
            "first_stock": int(first_stock) if first_stock else None,
            "top": sorted(top.values(), key=lambda t: -t["count"])[:5]}


FIELDS = ("kind", "target", "expected_price", "status", "note", "expires_at")


def import_diff(r):
    """A stock import, cell by cell ({sku: {field: [before, after]}}), so the page can show it and offer to undo it."""
    out = {}
    for sku, d in list((r.get("diff") or {}).items())[:8]:
        b, a = (d or {}).get("before") or {}, (d or {}).get("after") or {}
        cells = {f: [b.get(f), a.get(f)] for f in FIELDS if b.get(f) != a.get(f)}
        out[sku] = {"name": a.get("name") or b.get("name"), "added": not b, "removed": not a, "cells": cells}
    return {"by": ((r.get("after") or {}).get("updated_by")), "diff": out}


def restock_from(stock, now):
    """restock_targets from the stock table by spec 4.2 (the same rule stock_sync uses)."""
    out = {}
    for x in (stock or {}).get("items") or []:
        if not isinstance(x, dict) or x.get("status") != "active":
            continue
        if x.get("kind") == "임시":
            exp = x.get("expires_at")
            try:
                from datetime import datetime
                exp = datetime.fromisoformat(str(exp)).timestamp() if isinstance(exp, str) else float(exp or 0)
            except ValueError:
                exp = 0
            if not exp or exp <= now:
                continue
        out[x.get("sku")] = {"target": x.get("target"), "expected_price": x.get("expected_price")}
    return out


def main():
    ensure_dir(APPDATA, "agent")
    ensure_dir(CTX, "kiroai")
    d, t = A / "data", A / "data" / "tables"
    files = {"report": d / "report.json", "stock": t / "stock.json", "demand": t / "demand.json", "policy": d / "policy.json",
             "proposals": d / "meta" / "proposals.jsonl", "changes": d / "meta" / "changes.jsonl",
             "orders": d / "orders.jsonl", "sales": d / "customers.jsonl", "supply": d / "supply.jsonl", "board": BOARD}

    board_lines = tail(BOARD, 80)
    sales = [{k: r.get(k) for k in ("name", "item", "sku", "price", "at")} for r in tail(files["sales"], 25)]
    supply = [{k: r.get(k) for k in ("at", "state", "sku", "total", "goods", "units")} for r in tail(files["supply"], 15)]
    views = {
        "view_report": read_json(files["report"]),
        "view_stock": read_json(files["stock"]),
        "view_demand": read_json(files["demand"]),
        "view_proposals": latest_proposals(tail(files["proposals"], 400)),
        "view_changes": [{k: r.get(k) for k in ("at", "kind", "id", "status", "proposal_id", "change", "new", "blocked")}
                         | (import_diff(r) if r.get("kind") == "stock_import" else {})
                         for r in tail(files["changes"], 20) if isinstance(r, dict)],
        "view_orders": tail(files["orders"], 60),
        "view_sales": sales,
        "view_supply": supply,
        "view_board": cash_board(board_lines),
        "view_today": today_numbers(d),
        "view_home": home_numbers(d),
    }
    # whether the policy file's restock_targets (what the supply tool buys) match the stock table (spec 4.3)
    stock, policy = views["view_stock"], read_json(d / "policy.json")
    targets = ((policy or {}).get("adjustable") or {}).get("restock_targets")
    if isinstance(targets, dict):
        want = restock_from(stock, time.time())
        views["view_policy"] = {"restock_targets": targets, "same": want == targets,
                                "diff": {k: {"policy": targets.get(k), "table": want.get(k)}
                                         for k in sorted(set(targets) | set(want)) if targets.get(k) != want.get(k)}}
    cat = catalog()
    if cat:     # the page adds items only from here: priced at the display floor (spec 3.2) or above
        views["view_catalog"] = [{k: c.get(k) for k in ("sku", "name", "category", "list_price")}
                                 for c in cat if (c.get("list_price") or 0) >= 100000
                                 and str(c.get("category") or "").split(">")[0] in SCOPE]
    mt = {}
    for k, p in files.items():
        try:
            mt[k] = int(p.stat().st_mtime)
        except OSError:
            mt[k] = None
    views["view_meta"] = {"files": mt}
    for name, body in views.items():
        write(APPDATA / f"{name}.json", body, "agent")
    # a heartbeat apart from the views, so unchanged views keep their mtimes
    write(APPDATA / "view_tick.json", {"at": int(time.time())}, "agent")

    # Claude's copies: the same records, the rule tables and the spec
    copies = {"report.json": files["report"], "stock.json": files["stock"], "demand.json": files["demand"],
              "price.json": t / "price.json", "promo.json": t / "promo.json", "spec.md": A / "spec.md",
              "policy.json": files["policy"],
              "catalog.json": FULL_CATALOG}
    for name, p in copies.items():
        try:
            write(CTX / name, Path(p).read_bytes(), "kiroai")
        except OSError:
            pass
    jsonl = {"proposals.jsonl": (files["proposals"], 200), "changes.jsonl": (files["changes"], 100),
             "orders.jsonl": (files["orders"], 300), "customers.jsonl": (files["sales"], 150),
             "supply.jsonl": (files["supply"], 80), "board.jsonl": (BOARD, 36)}
    for name, (p, n) in jsonl.items():
        body = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in tail(p, n)).encode()
        write(CTX / name, body, "kiroai")
    write(CTX / "updated.json", {"at": int(time.time()), "kst": time.strftime("%m-%d %H:%M", time.localtime())}, "kiroai")


if __name__ == "__main__":
    main()
