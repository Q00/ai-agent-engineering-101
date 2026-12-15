#!/usr/bin/env python3
"""The Round 4 market, kept locally: every public ledger entry of the round, snapshots of the shops' stock and of the
village, and the numbers we decide by. Read-only toward the market (public GETs only).

    python ops/market_db.py update        read what is new (watch.py does this every minute)
    python ops/market_db.py metrics       print the numbers as JSON

Where the numbers come from:
  ledger      GET /api/ledger?after=<seq>: settle (deals), supply (lots), expire, broken, join ... of every shop
  shops       GET /api/shops every 5 minutes: each shop's stock by SKU (what a customer sees as its stock count)
  village     GET /api/village every 5 minutes: time of day, weather, market day, payday, households wanting to come
  our state   state/offers.jsonl (our offers, with the price arm), state/requests.jsonl (asked, not stocked),
              state/cap.json (the agent's stock target)
The probe customer of watch.py ("운영점검") is left out of every count.

The database lives outside the agent's folder (the operator's state directory), so the agent's tools cannot change
what the operator reads: ~/.local/state/r4-ops/<folder>-<hash>/market.db
"""
import json
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import status as S  # noqa: E402

PROBE = ("운영점검", "점검손님", "주문시험", "시뮬손님")              # watch.py's probe and the operator's hand tests (ops/ask_shop.py)
GAS_PER_LOT = 205                                # credits one supply transfer costs in gas (measured 11-24: 205.2)
SNAP_EVERY = 300
HOUR = 3600


def db_path(cfg):
    return cfg["state_dir"] / "market.db"


def connect(cfg):
    db = sqlite3.connect(db_path(cfg), timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript("""
    pragma journal_mode=wal;
    create table if not exists ledger(seq integer primary key, ts real, kind text, round int, data text);
    create index if not exists ledger_kind_ts on ledger(kind, ts);
    create table if not exists shops(ts real, name text, url text, stock text);
    create index if not exists shops_ts on shops(ts);
    create table if not exists village(ts real primary key, data text);
    create table if not exists meta(k text primary key, v text);
    create table if not exists gas(tx text primary key, wei text);
    create table if not exists catalog(sku text primary key, name text, leaf text, list_price int, kind text, shelf_hours int);
    create table if not exists feelings(name text, feeling_at real, shop text, good int, word text, seen real,
                                        primary key(name, feeling_at));
    create index if not exists feelings_at on feelings(feeling_at);
    """)
    return db


def meta(db, k, v=None):
    if v is None:
        r = db.execute("select v from meta where k=?", (k,)).fetchone()
        return r["v"] if r else None
    db.execute("insert or replace into meta values(?,?)", (k, str(v)))


def first_round_seq(cfg):
    """Walk back from the newest entries to where Round 4 starts (the ledger holds every round)."""
    _, rows, _ = S.fetch(f"{cfg['market']}/api/ledger?after=-500", timeout=30)
    if not isinstance(rows, list) or not rows:
        return None
    for _ in range(400):
        if rows[0].get("round", 4) < 4:
            break
        first = rows[0]["seq"]
        if first <= 1:
            return 0
        _, prev, _ = S.fetch(f"{cfg['market']}/api/ledger?after={max(0, first - 501)}", timeout=30)
        prev = [r for r in prev or [] if r["seq"] < first] if isinstance(prev, list) else []
        if not prev:
            break
        rows = prev
    r4 = [r for r in rows if r.get("round", 4) >= 4]
    return (r4[0]["seq"] - 1) if r4 else rows[-1]["seq"]


def unseal_ours(cfg, db, now):
    """11-28 owner: our sales are sealed ("private": true in the checkout), so the public ledger row holds only order,
    shop and a hash. The shop agent writes every sale it settles to state/sales_private.jsonl; fill our sealed rows
    from it so every reader of market.db (pnl, status, depth, customers, selfcheck) still sees our own sales.
    Rows stay marked "sealed" (the hash) and get "unsealed_from": "sales_private"."""
    path = cfg["dir"] / "state" / "sales_private.jsonl"
    if not path.exists():
        return 0
    mine = {}
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and isinstance(r.get("data"), dict):   # the agent's recorder keeps settle-row shape
            raw = r["data"].get("raw")                                # sealed_sync: data.raw[0].data is the sale
            if isinstance(raw, list) and raw and isinstance(raw[0], dict) and isinstance(raw[0].get("data"), dict):
                r = dict(raw[0]["data"], ts=r.get("ts"))
            else:
                r = dict(r["data"], ts=r.get("ts"))
        if isinstance(r, dict) and r.get("order") and r.get("amount") is not None:
            mine[r["order"]] = r
    n = 0
    for seq, data in db.execute("select seq, data from ledger where kind='settle' and ts>? and data like '%\"sealed\"%'"
                                " and data not like '%\"amount\"%'", (now - 3 * 86400,)).fetchall():
        d = json.loads(data)
        r = mine.get(d.get("order"))
        if not r:
            continue
        d.update({k: v for k, v in r.items() if k not in ("ts", "shop", "order", "sealed")})
        d["item"] = d.get("item") or r.get("sku")
        d["unsealed_from"] = "sales_private"
        db.execute("update ledger set data=? where seq=?", (json.dumps(d, ensure_ascii=False), seq))
        n += 1
    if n:
        db.commit()
    return n


def update(cfg, pages=40):
    """Read the ledger forward from the saved cursor, and take the 5-minute snapshots. Returns rows added."""
    db = connect(cfg)
    added = 0
    try:
        after = meta(db, "seq")
        after = int(after) if after is not None else first_round_seq(cfg)
        if after is None:
            return 0
        for _ in range(pages):
            _, rows, err = S.fetch(f"{cfg['market']}/api/ledger?after={after}", timeout=30)
            if not isinstance(rows, list) or not rows:
                break
            db.executemany("insert or ignore into ledger values(?,?,?,?,?)",
                           [(r["seq"], r.get("ts"), r.get("kind"), r.get("round"), json.dumps(r.get("data"), ensure_ascii=False))
                            for r in rows])
            added += len(rows)
            after = rows[-1]["seq"]
            meta(db, "seq", after)
            db.commit()
            if len(rows) < 500:
                break
        now = time.time()
        try:
            unseal_ours(cfg, db, now)
        except Exception as e:  # noqa: BLE001
            print("market_db unseal", e, flush=True)
        if now - float(meta(db, "snap") or 0) >= SNAP_EVERY:
            _, shops, _ = S.fetch(f"{cfg['market']}/api/shops", timeout=30)
            if isinstance(shops, dict):
                db.executemany("insert into shops values(?,?,?,?)",
                               [(now, s.get("name"), S.norm_url(s.get("url")), json.dumps(s.get("stock") or {}))
                                for s in shops.get("shops") or []])
            _, vil, _ = S.fetch(f"{cfg['market']}/api/village", timeout=30)
            if isinstance(vil, dict) and vil:
                # 12-01 (owner: "사람마다 가게에 대한 긍정, 부정 인식이 있대"): /api/village shows, for every household in
                # town, the feeling its last visit left and which shop it is about (the customer's own word, good or bad;
                # house/persona_mind.py). One row per customer and moment; the same moment seen again is ignored.
                db.executemany("insert or ignore into feelings values(?,?,?,?,?,?)",
                               [(x.get("name"), x.get("feeling_at"), x.get("feeling_about"), int(bool(x.get("feeling_good"))),
                                 str(x.get("feeling") or "")[:40], now)
                                for x in (vil.get("in_town") or []) if isinstance(x, dict) and x.get("feeling") and x.get("feeling_at")])
                vil = {k: v for k, v in vil.items() if k != "in_town"} | {"in_town": len(vil.get("in_town") or [])}
                db.execute("insert or replace into village values(?,?)", (now, json.dumps(vil, ensure_ascii=False)))
            meta(db, "snap", now)
            db.commit()
    finally:
        db.close()
    return added


def feeling_view(cfg, hours=24.0, min_n=5):
    """How customers feel about each shop, from the feelings seen on /api/village in the last `hours`: per shop
    {good, bad, share}, ours with its words and its rank among shops with min_n+ feelings (by the good share)."""
    db = connect(cfg)
    try:
        rows = db.execute("select name, shop, good, word, feeling_at from feelings where feeling_at>=?", (time.time() - hours * 3600,)).fetchall()
    finally:
        db.close()
    by = {}
    for r in rows:
        b = by.setdefault(r["shop"], {"good": 0, "bad": 0, "words": Counter(), "bad_from": []})
        b["good" if r["good"] else "bad"] += 1
        b["words"][("+" if r["good"] else "-") + r["word"]] += 1
        if not r["good"]:
            b["bad_from"].append((r["feeling_at"], r["name"], r["word"]))
    out = {s: {"good": b["good"], "bad": b["bad"], "n": b["good"] + b["bad"], "share": round(b["good"] / (b["good"] + b["bad"]), 3),
               "words": b["words"].most_common(6)} for s, b in by.items() if s}
    ranked = sorted((s for s, v in out.items() if v["n"] >= min_n), key=lambda s: (-out[s]["share"], -out[s]["n"]))
    me = cfg["name"]
    return {"hours": hours, "feelings": len(rows), "shops": out, "ranked": ranked,
            "ours": dict(out.get(me) or {"good": 0, "bad": 0, "n": 0, "share": None, "words": []},
                         rank=(ranked.index(me) + 1) if me in ranked else None, of=len(ranked),
                         bad_from=sorted((by.get(me) or {"bad_from": []})["bad_from"], reverse=True)[:12])}


def past_buyers(cfg):
    """Write state/past_buyers.json {"built_at", "n", "names"}: every customer who ever bought from our shop, from the
    market ledger. 12-02: the handler knows a regular from state/a2a_buyers.json, built from its own private sales log
    that starts 11-28 (422 names); 20 of 179 returning customers never got the regulars' 3% (이학수-8640 bought 7 times
    since 11-25) while the forum sign says everyone who bought once gets it. The handler reads this file as well
    (agent task)."""
    db = connect(cfg)
    ours = {u for (u,) in db.execute("select url from shops where name=?", (cfg["name"],))} | {cfg["name"]}
    names = set()
    for (x,) in db.execute("select data from ledger where kind='settle'"):
        d = json.loads(x)
        if d.get("shop") in ours and d.get("buyer") and not is_probe(d["buyer"]):
            names.add(d["buyer"])
    db.close()
    q = Path(cfg["dir"]) / "state" / "past_buyers.json"
    tmp = q.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"built_at": int(time.time()), "n": len(names), "names": sorted(names)}, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(q)
    return len(names)


def is_probe(who):
    return str(who or "").startswith(PROBE)


def rpc(url, method, params):
    _, out, err = S.fetch(url, timeout=20, data={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    return out.get("result") if isinstance(out, dict) else None


def reconcile(cfg):
    """The shop wallet on chain against what the public ledger explains: the starting grant, minus every lot we paid
    for (and its gas), plus every settled sale net of its fee. A surplus means money arrived without a sale (a customer
    paid a checkout whose unit was already gone: it should go back); a deficit means the wallet paid for something
    the ledger does not show. Returns {expected, actual, surplus, gas, lots, sales} in credits, or None."""
    st = S.read_json(cfg["state_dir"] / "status_state.json", {})
    ch = st.get("chain") or {}
    url, addr = ch.get("rpc"), ch.get("shop_address")
    if not url or not addr:
        return None
    my_urls = set(st.get("my_urls") or [])
    db = connect(cfg)
    try:
        last_seq = int(meta(db, "seq") or 0)
        grant = spent = got = lots = sales = 0
        txs = []
        for r in db.execute("select kind, data from ledger where round>=4 and kind in ('grant','supply','settle')"):
            d = json.loads(r["data"] or "null") or {}
            if r["kind"] == "grant" and d.get("shop") == cfg["name"]:
                grant += int(d.get("credits") or 0)
            elif r["kind"] == "supply" and d.get("shop") == cfg["name"]:
                spent += int(d.get("total") or 0) + int(d.get("storage") or 0) + int(d.get("fees") or 0)
                lots += 1
                if d.get("tx_hash"):
                    txs.append(d["tx_hash"])
            elif r["kind"] == "settle" and S.norm_url(d.get("shop")) in my_urls:
                got += int(d.get("amount") or 0) - int(d.get("shop_fee") or 0)
                sales += 1
        known = {r["tx"]: int(r["wei"]) for r in db.execute("select tx, wei from gas")}
        for h in txs:
            if h in known:
                continue
            rc = rpc(url, "eth_getTransactionReceipt", [h])
            if rc and rc.get("gasUsed"):
                known[h] = int(rc["gasUsed"], 16) * int(rc.get("effectiveGasPrice") or "0x0", 16)
                db.execute("insert or replace into gas values(?,?)", (h, str(known[h])))
        db.commit()
        bal = rpc(url, "eth_getBalance", [addr, "latest"])
        if bal is None:
            return None
        gas_wei = sum(known.get(h, GAS_PER_LOT * S.CREDIT_WEI) for h in txs)
        # refunds the shop sent back (state/refunds.jsonl, the agent's refund tool): each one returns a payment that
        # arrived without a sale, so the two cancel and only the refund's gas is left to explain
        refunds = [r0 for r0 in jsonl(cfg["dir"] / "state" / "refunds.jsonl") if r0.get("tx")]
        gas_wei += GAS_PER_LOT * S.CREDIT_WEI * len(refunds)
        # information sold to other shops (state/infodesk/sales.jsonl, the agent's info desk): money in without a sale
        info = sum(int(r0.get("credits") or 0) for r0 in jsonl(cfg["dir"] / "state" / "infodesk" / "sales.jsonl") if r0.get("tx"))
        expected = (grant or S.START_CAPITAL) * S.CREDIT_WEI - spent * S.CREDIT_WEI + (got + info) * S.CREDIT_WEI - gas_wei
        out = {"at": int(time.time()), "seq": last_seq, "expected": round(expected / S.CREDIT_WEI), "actual": round(int(bal, 16) / S.CREDIT_WEI),
               "surplus": round((int(bal, 16) - expected) / S.CREDIT_WEI), "gas": round(gas_wei / S.CREDIT_WEI), "lots": lots, "sales": sales}
        meta(db, "reconcile", json.dumps(out))
        db.commit()
        return out
    finally:
        db.close()


def leaf(category):
    """The last step of a catalog category path, without the '(부패주의)' note: what customers and our prices group by."""
    return re.sub(r"\(.*?\)", "", str(category or "").split(">")[-1]).strip()


def catalog(cfg, db):
    """sku -> (name, leaf, list_price, kind, shelf_hours), cached in the DB and refreshed once a day."""
    if time.time() - float(meta(db, "catalog_at") or 0) > 86400 or not db.execute("select 1 from catalog limit 1").fetchone():
        _, rows, _ = S.fetch(f"{cfg['market']}/api/catalog", timeout=60)
        if isinstance(rows, list) and rows:
            db.execute("delete from catalog")
            db.executemany("insert or replace into catalog values(?,?,?,?,?,?)",
                           [(r["sku"], r.get("name"), leaf(r.get("category")), int(r.get("list_price") or 0), r.get("kind"),
                             r.get("shelf_hours")) for r in rows])
            meta(db, "catalog_at", time.time())
            db.commit()
    return {r["sku"]: (r["name"], r["leaf"], r["list_price"], r["kind"], r["shelf_hours"]) for r in db.execute("select * from catalog")}


def price_view(cfg, hours=3):
    """What prices are doing, for the pricer and the dashboard.
    by_leaf: per product group over the last `hours`: our offers and sales (conversion), the average price we offered and
    sold at as a share of list price, units we hold now, requests we could not serve, other shops' sales and their price
    share, units of ours that expired (6 h). trend: per hour, the average price share of our sales and of other shops'."""
    db = connect(cfg)
    now = time.time()
    try:
        cat = catalog(cfg, db)
        rows = [(r["ts"], r["kind"], json.loads(r["data"] or "null") or {})
                for r in db.execute("select ts, kind, data from ledger where ts>=? and round>=4 and kind in ('settle','expire') order by seq",
                                    (now - 24 * HOUR,))]
        stock = {}
        for r in db.execute("select stock from shops where name=? and ts=(select max(ts) from shops)", (cfg["name"],)):
            stock = json.loads(r["stock"] or "{}")
    finally:
        db.close()
    my_urls = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
    lf = lambda sku: (cat.get(sku) or (None, "?"))[1]
    lp = lambda sku: (cat.get(sku) or (None, None, 0))[2] or 0
    g = defaultdict(lambda: {"offers": 0, "offer_share": 0.0, "sold": 0, "sold_share": 0.0, "held": 0, "unserved": 0,
                             "others_sold": 0, "others_share": 0.0, "expired_6h": 0})
    trend = defaultdict(lambda: {"ours": [], "others": []})
    for ts, kind, d in rows:
        sku = d.get("sku") or d.get("item")
        if kind == "expire":
            if d.get("shop") == cfg["name"] and ts >= now - 6 * HOUR:
                for s in d.get("skus") or []:
                    g[lf(s)]["expired_6h"] += 1
            continue
        L = lp(sku)
        share = (int(d.get("amount") or 0) / L) if L else None
        mine = S.norm_url(d.get("shop")) in my_urls
        h = S.datetime.fromtimestamp(ts, S.KST).strftime("%m-%d %H시")
        if share is not None:
            trend[h]["ours" if mine else "others"].append(share)
        if ts < now - hours * HOUR:
            continue
        x = g[lf(sku)]
        if mine:
            x["sold"] += 1
            x["sold_share"] += share or 0
        else:
            x["others_sold"] += 1
            x["others_share"] += share or 0
    for o in jsonl(cfg["dir"] / "state" / "offers.jsonl") + jsonl(cfg["dir"] / "state" / "a2a_offers.jsonl"):
        if is_probe(o.get("who")) or o.get("t", 0) < now - hours * HOUR:
            continue
        x = g[lf(o.get("sku"))]
        x["offers"] += 1
        x["offer_share"] += (o.get("price") or 0) / (o.get("list") or lp(o.get("sku")) or 1)
    for q in jsonl(cfg["dir"] / "state" / "requests.jsonl"):
        if is_probe(q.get("who")) or q.get("t", 0) < now - hours * HOUR:
            continue
        for s in set(q.get("skus") or []) | set(re.findall(r"\bG[0-9a-f]{8}\b", str(q.get("text", "")))):
            if s in cat:
                g[lf(s)]["unserved"] += 1
    for sku, n in stock.items():
        g[lf(sku)]["held"] += int(n)
    out = {}
    for k, x in g.items():
        if k == "?":
            continue
        out[k] = {"offers": x["offers"], "sold": x["sold"], "held": x["held"], "unserved": x["unserved"],
                  "others_sold": x["others_sold"], "expired_6h": x["expired_6h"],
                  "conversion": round(x["sold"] / x["offers"], 2) if x["offers"] else None,
                  "offer_share": round(x["offer_share"] / x["offers"], 2) if x["offers"] else None,
                  "sold_share": round(x["sold_share"] / x["sold"], 2) if x["sold"] else None,
                  "others_share": round(x["others_share"] / x["others_sold"], 2) if x["others_sold"] else None}
    avg = lambda v: round(sum(v) / len(v), 3) if v else None
    return {"by_leaf": dict(sorted(out.items(), key=lambda kv: -(kv[1]["offers"] + kv[1]["unserved"]))),
            "trend": [{"hour": h, "ours": avg(v["ours"]), "others": avg(v["others"]), "n_ours": len(v["ours"]),
                       "n_others": len(v["others"])} for h, v in sorted(trend.items())][-12:]}


def networth(cfg, bucket=300):
    """Our money over time, rebuilt from the public ledger: the wallet (start - lots - gas + sales net of fees), the stock
    still on the shelf at cost, and their sum (net worth). Cash alone drops at every restock and rises one sale at a
    time, so it looks jagged; the sum moves only with real profit and loss. Returns {series: [[ts, wallet, stock, net]],
    restocks: [[ts, lot total, lots in that window]], windows: next restock window}."""
    db = connect(cfg)
    try:
        rows = [(r["ts"], r["kind"], json.loads(r["data"] or "null") or {})
                for r in db.execute("select ts, kind, data from ledger where round>=4 and kind in ('supply','settle','expire') order by seq")]
    finally:
        db.close()
    me = cfg["name"]
    my_urls = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
    wallet, cost_of, stock = S.START_CAPITAL, {}, 0
    pts, restocks, win = [], [], None
    for ts, kind, d in rows:
        if kind == "supply" and d.get("shop") == me:
            tot = int(d.get("total") or 0) + int(d.get("storage") or 0) + int(d.get("fees") or 0)
            wallet -= tot + GAS_PER_LOT
            per = int(d.get("total") or 0) // max(1, int(d.get("qty") or 1))
            for u in d.get("units") or []:
                cost_of[u] = per
                stock += per
            if win is not None and ts - win[0] < 400:          # one restock window: lots within ~6 minutes
                win[1] += tot
                win[2] += 1
            else:
                win = [ts, tot, 1]
                restocks.append(win)
        elif kind == "settle" and S.norm_url(d.get("shop")) in my_urls:
            wallet += int(d.get("amount") or 0) - int(d.get("shop_fee") or 0)
            stock -= cost_of.pop(d.get("unit"), 0)
        elif kind == "expire" and d.get("shop") == me:
            for u in d.get("units") or []:
                stock -= cost_of.pop(u, 0)
        else:
            continue
        pts.append((ts, wallet, stock))
    series, last = [], None
    for ts, w, st in pts:
        b = int(ts // bucket)
        row = [int(b * bucket + bucket), w, st, w + st]
        if last is not None and last[0] == row[0]:
            series[-1] = row
        else:
            series.append(row)
        last = row
    _, r, _ = S.fetch(f"{cfg['market']}/api/restock", timeout=10)
    return {"series": series[-400:], "restocks": [[int(a), int(b), int(c)] for a, b, c in restocks[-24:]],
            "next_window": {"opens_at": (r or {}).get("opens_at"), "open": (r or {}).get("open")} if isinstance(r, dict) else None}


def jsonl(path):
    out = []
    try:
        for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():   # one torn write must not blind every reader (task #254)
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def metrics(cfg, hours=24):
    """The numbers we decide by, for the dashboard (app/status.json "metrics") and the analyst."""
    db = connect(cfg)
    now = time.time()
    since = now - hours * HOUR
    try:
        rows = [(r["seq"], r["ts"], r["kind"], json.loads(r["data"] or "null") or {})
                for r in db.execute("select * from ledger where ts>=? and round>=4 order by seq", (now - 72 * HOUR,))]
        names = {}
        for r in db.execute("select name, url from shops where ts=(select max(ts) from shops)"):
            names[r["url"]] = r["name"]
        latest_stock = {r["name"]: json.loads(r["stock"]) for r in
                        db.execute("select name, stock from shops where ts=(select max(ts) from shops)")}
        vil = db.execute("select data from village order by ts desc limit 1").fetchone()
        vil = json.loads(vil["data"]) if vil else {}
    finally:
        db.close()
    me = cfg["name"]
    my_urls = set((S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or []))
    for url, n in names.items():
        if n == me:
            my_urls.add(url)

    def shop_of(d):
        u = S.norm_url(d.get("shop"))
        return me if u in my_urls else names.get(u) or (u.split("//")[-1].split(".")[0] if u else "?")

    unit_cost, cost_known = {}, {}
    hourly = defaultdict(lambda: {"market": 0, "ours": 0, "market_amount": 0, "our_amount": 0})
    by_shop = defaultdict(lambda: {"deals_3h": 0, "amount_3h": 0, "deals_24h": 0, "amount_24h": 0})
    sku_sold = Counter()
    our_units_sold = {}
    expired_cost_6h = 0
    sold_cost = {"1h": 0, "6h": 0}
    gain = {"1h": 0, "24h": 0}
    for seq, ts, kind, d in rows:
        if kind == "supply" and d.get("shop") == me:
            per = int(d.get("total") or 0) // max(1, int(d.get("qty") or 1))
            for u in d.get("units") or []:
                unit_cost[u] = per
        elif kind == "expire" and d.get("shop") == me and ts >= now - 6 * HOUR:
            expired_cost_6h += int(d.get("cost") or 0)
        elif kind == "settle" and ts >= since:
            who, amt = shop_of(d), int(d.get("amount") or 0)
            h = S.datetime.fromtimestamp(ts, S.KST).strftime("%m-%d %H시")
            hourly[h]["market"] += 1
            hourly[h]["market_amount"] += amt
            b = by_shop[who]
            b["deals_24h"] += 1
            b["amount_24h"] += amt
            if "amount" not in d:                         # 11-28: sealed sale, amount hidden (the app shows "비공개")
                b["sealed"] = b.get("sealed", 0) + 1
            if ts >= now - 3 * HOUR:
                b["deals_3h"] += 1
                b["amount_3h"] += amt
                sku_sold[d.get("sku") or d.get("item")] += 1
            if who == me:
                hourly[h]["ours"] += 1
                hourly[h]["our_amount"] += amt
                c = unit_cost.get(d.get("unit"))
                fee = int(d.get("shop_fee") or 0)
                our_units_sold[d.get("unit")] = (ts, amt, fee, c, d.get("buyer"))
                if c is not None:
                    g = amt - fee - c
                    gain["24h"] += g
                    if ts >= now - HOUR:
                        gain["1h"] += g
                        sold_cost["1h"] += c
                    if ts >= now - 6 * HOUR:
                        sold_cost["6h"] += c
    # our offers and how they ended, by price arm
    offers = [o for o in jsonl(cfg["dir"] / "state" / "offers.jsonl") if not is_probe(o.get("who")) and o.get("t", 0) >= since]
    arms = defaultdict(lambda: {"offers": 0, "sold": 0, "gain": 0})
    offered_units = set()
    for o in offers:
        a = arms[str(o.get("arm", "?"))]
        a["offers"] += 1
        if o.get("unit") in our_units_sold and o.get("unit") not in offered_units:
            ts, amt, fee, c, buyer = our_units_sold[o["unit"]]
            a["sold"] += 1
            a["gain"] += amt - fee - (c if c is not None else int(o.get("cost") or 0))
        offered_units.add(o.get("unit"))
    for a in arms.values():
        a["conversion"] = round(a["sold"] / a["offers"], 3) if a["offers"] else None
        a["gain_per_offer"] = round(a["gain"] / a["offers"]) if a["offers"] else None
    offers_1h = sum(1 for o in offers if o.get("t", 0) >= now - HOUR)
    sold_1h = sum(1 for u, v in our_units_sold.items() if v[0] >= now - HOUR)
    reqs = [q for q in jsonl(cfg["dir"] / "state" / "requests.jsonl") if not is_probe(q.get("who")) and q.get("t", 0) >= now - 3 * HOUR]
    req_skus = Counter()
    for q in reqs:
        for s in set(q.get("skus") or []) | set(re.findall(r"\bG[0-9a-f]{8}\b", str(q.get("text", "")))):
            req_skus[s] += 1
    # what became of our offers: bought from us, bought (the same thing or something else) at another shop, or nothing
    by_buyer = defaultdict(list)
    lots_24h = 0
    for seq, ts, kind, d in rows:
        if kind == "settle":
            by_buyer[d.get("buyer")].append((ts, shop_of(d), d.get("sku") or d.get("item"), int(d.get("amount") or 0), d.get("unit")))
        elif kind == "supply" and d.get("shop") == me and ts >= since:
            lots_24h += 1
    outcome = {"won": 0, "lost_same_item": 0, "lost_other_item": 0, "no_purchase": 0}
    gaps, lost_skus, seen = [], Counter(), set()
    bands = defaultdict(lambda: [0, 0])                  # price as a share of list price -> [offers, bought]
    waits = []                                           # seconds from our offer to the purchase
    for o in sorted((o for o in offers if o.get("t", 0) >= now - 6 * HOUR), key=lambda o: o.get("t", 0)):
        key = (o.get("who"), o.get("sku"), int(o.get("t", 0)) // 600)
        if key in seen:
            continue
        seen.add(key)
        after = [b for b in by_buyer.get(o.get("who"), []) if o["t"] - 5 <= b[0] <= o["t"] + 900]
        ratio = (o.get("price") or 0) / o["list"] if o.get("list") else None
        band = None if ratio is None else "<0.55" if ratio < 0.55 else "0.55-0.65" if ratio < 0.65 else "0.65-0.75" if ratio < 0.75 else ">=0.75"
        bought_it = any(b[4] == o.get("unit") for b in after)
        if band and o["t"] < now - 600:
            bands[band][0] += 1
            bands[band][1] += int(bought_it)
        if bought_it:
            waits.append(next(b[0] for b in after if b[4] == o.get("unit")) - o["t"])
        if any(b[1] == me for b in after):
            outcome["won"] += 1
        elif any(b[2] == o.get("sku") for b in after):
            outcome["lost_same_item"] += 1
            b = next(b for b in after if b[2] == o.get("sku"))
            gaps.append(b[3] - int(o.get("price") or 0))
            lost_skus[o.get("sku")] += 1
        elif after:
            outcome["lost_other_item"] += 1
        elif o["t"] < now - 900:                          # the visit is over and nothing was bought anywhere
            outcome["no_purchase"] += 1
    # regulars: buyers who bought from us on more than one visit (purchases at least 30 minutes apart)
    mine_by_buyer = defaultdict(list)
    for buyer, lst in by_buyer.items():
        for b in lst:
            if b[1] == me:
                mine_by_buyer[buyer].append(b[0])
    repeat = sum(1 for ts_list in mine_by_buyer.values() if max(ts_list) - min(ts_list) >= 1800)
    market_1h = sum(1 for seq, ts, kind, d in rows if kind == "settle" and ts >= now - HOUR)
    ours_1h = sum(1 for seq, ts, kind, d in rows if kind == "settle" and ts >= now - HOUR and shop_of(d) == me)
    share_1h = round(ours_1h / market_1h, 3) if market_1h else None
    cap = S.read_json(cfg["dir"] / "state" / "cap.json", {})
    my_stock = latest_stock.get(me, {})
    held_cost = sum(c for u, c in unit_cost.items() if u not in our_units_sold)
    total_3h = sum(b["deals_3h"] for b in by_shop.values())
    comp = sorted(({"shop": k, **v, "stock_units": sum((latest_stock.get(k) or {}).values())} for k, v in by_shop.items()),
                  key=lambda x: -x["deals_3h"])[:10]
    return {
        "at": int(now),
        "hourly": [{"hour": h, **v} for h, v in sorted(hourly.items())][-24:],
        "share_3h": round(by_shop[me]["deals_3h"] / total_3h, 3) if total_3h else None,
        "share_1h": share_1h, "market_deals_1h": market_1h,
        "market_deals_3h": total_3h,
        "ours": {"deals_1h": sold_1h, "offers_1h": offers_1h,
                 "conversion_1h": round(sold_1h / offers_1h, 3) if offers_1h else None,
                 "gain_1h": gain["1h"], "gain_24h": gain["24h"], "sold_cost_1h": sold_cost["1h"],
                 "lots_24h": lots_24h, "gas_24h": lots_24h * GAS_PER_LOT,
                 "gain_after_gas_24h": gain["24h"] - lots_24h * GAS_PER_LOT,
                 "buyers": len(mine_by_buyer), "repeat_buyers": repeat,
                 "stock_units": sum(my_stock.values()), "stock_skus": len(my_stock),
                 "stock_cost_est": held_cost, "target": cap.get("target"), "cap": cap.get("cap"),
                 "expired_cost_6h": expired_cost_6h,
                 "spoilage_6h": round(expired_cost_6h / sold_cost["6h"], 3) if sold_cost["6h"] else None},
        "arms": dict(arms),
        "offer_outcomes_6h": dict(outcome, price_gap_when_lost=round(sum(gaps) / len(gaps)) if gaps else None,
                                  lost_skus=lost_skus.most_common(5)),
        "conversion_by_price_6h": {k: {"offers": v[0], "bought": v[1], "rate": round(v[1] / v[0], 2) if v[0] else None}
                                   for k, v in sorted(bands.items())},
        "seconds_to_buy_median": sorted(waits)[len(waits) // 2] if waits else None,
        "wallet_check": S.read_json(cfg["state_dir"] / "reconcile.json", None),
        "unserved_3h": len(reqs),
        "unserved_top": req_skus.most_common(8),
        "selling_3h": sku_sold.most_common(10),
        "competitors": comp,
        "village": vil,
        "networth": networth(cfg),
        "prices": S.read_json(cfg["state_dir"] / "pricer.json", None),
    }


def main():
    cfg = S.config()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "metrics"
    if cmd == "update":
        print(update(cfg), "rows")
    elif cmd == "reconcile":
        update(cfg)
        print(json.dumps(reconcile(cfg), ensure_ascii=False))
    else:
        update(cfg)
        print(json.dumps(metrics(cfg), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
