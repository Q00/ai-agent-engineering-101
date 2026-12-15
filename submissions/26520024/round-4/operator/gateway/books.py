"""The shop's books and the market's prices, computed in code from the market's public ledger. No model, no token.

Why: on 2026-11-25/26 the agent's own diagnostic tools read a short window of the ledger and reported "0 settles" for
two days while the shop had in fact sold 21 units; the team froze buying and chased a checkout bug that did not exist.
The ledger settles the question by unit id (supply entries carry our shop name and our unit ids; a settle entry whose
unit is one of ours is our sale), so the gateway keeps that count itself and puts it in the team's prompts as ground
truth, the same way clock.py gives the market's time.

    GET /api/ledger?after=<seq>   500 entries a page, read incrementally every REFRESH seconds
    GET /api/catalog              sku -> name, list_price (read once)
"""
import json
import statistics
import threading
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

REFRESH = 300
MARKET_WINDOW = 24 * 3600          # market price statistics look this far back
KEEP_SETTLES = 48 * 3600
CROWD_WINDOW = 4 * 3600            # the 'not crowded' test looks this far back (owner, 2026-11-27: a day is too long)
KST = 9 * 3600
GRADE_SHARE = {"A": 0.80, "B": 0.67, "C": 0.56}   # paid / list by grade, measured 2026-11-26 over 3,923 settles


def get(url, timeout=30):
    req = urllib.request.Request(url, headers={"user-agent": "r4-team-books"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


class Books:
    def __init__(self, market, shop, state_file, fetch=get, clock=time.time):
        self.base, self.shop, self.file, self.fetch, self.clock = market.rstrip("/"), shop, Path(state_file), fetch, clock
        self.lock = threading.Lock()
        self.seq, self.round = 0, None
        self.units = {}            # our unit id -> {sku, cost, ts, kind?}
        self.sold = {}             # our unit id -> {ts, amount, grade, fee}
        self.expired = {}          # our unit id -> ts
        self.storage = 0           # storage we paid with lots
        self.settles = []          # market-wide, recent: [ts, sku, grade, amount, hours_left or None, shop]
        self.supplies = []         # market-wide, recent: [ts, sku, qty, shop]
        self.catalog, self.updated, self.error = {}, None, None
        self.load()

    # --- state on disk (so a restart does not re-read the whole ledger)

    def load(self):
        try:
            d = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if d.get("shop") != self.shop or "supplies" not in d:   # books from before supplies were kept: read again
            return
        self.seq, self.round = d.get("seq", 0), d.get("round")
        self.units, self.sold, self.expired = d.get("units", {}), d.get("sold", {}), d.get("expired", {})
        self.storage, self.settles = d.get("storage", 0), d.get("settles", [])
        self.supplies = d.get("supplies", [])

    def save(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"shop": self.shop, "seq": self.seq, "round": self.round, "units": self.units,
                                   "sold": self.sold, "expired": self.expired, "storage": self.storage,
                                   "settles": self.settles, "supplies": self.supplies}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.file)

    # --- reading the ledger

    def take(self, e):
        d, kind, ts = e.get("data") or {}, e.get("kind"), e.get("ts") or 0
        if kind == "round":                              # a new round: the books start over
            self.round = d.get("round")
            self.units, self.sold, self.expired, self.storage, self.settles = {}, {}, {}, 0, []
            self.supplies = []
        elif kind == "supply":
            n = max(1, int(d.get("qty") or len(d.get("units") or []) or 1))
            self.supplies.append([ts, d.get("sku"), n, d.get("shop")])
            if d.get("shop") != self.shop:
                return
            for u in d.get("units") or []:
                self.units[u] = {"sku": d.get("sku"), "cost": round((d.get("total") or 0) / n), "ts": ts}
            self.storage += int(d.get("storage") or 0)
        elif kind == "expire" and d.get("shop") == self.shop:
            for u in d.get("units") or []:
                self.expired[u] = ts
        elif kind == "settle" and "amount" in d:
            left = (d["expires_at"] - ts) / 3600 if d.get("expires_at") else None
            self.settles.append([ts, d.get("sku") or d.get("item"), d.get("grade"), d["amount"],
                                 None if left is None else round(left, 1), d.get("shop")])
            if d.get("unit") in self.units:
                self.sold[d["unit"]] = {"ts": ts, "amount": d["amount"], "grade": d.get("grade"),
                                        "fee": d.get("shop_fee") or (d["amount"] // 100 + 210)}

    def refresh(self, max_pages=80):
        try:
            if not self.catalog:
                self.catalog = {r["sku"]: r for r in self.fetch(self.base + "/api/catalog")}
            with self.lock:
                for _ in range(max_pages):
                    page = self.fetch(self.base + "/api/ledger?" + urllib.parse.urlencode({"after": self.seq}))
                    if not page:
                        break
                    for e in page:
                        self.take(e)
                    self.seq = page[-1]["seq"]
                    if len(page) < 500:
                        break
                cut = self.clock() - KEEP_SETTLES - 3600
                self.settles = [s for s in self.settles if s[0] >= cut]
                self.supplies = [s for s in self.supplies if s[0] >= cut]
                self.updated, self.error = self.clock(), None
                self.save()
        except Exception as e:                           # keep the last books; say how old they are
            self.error = f"{type(e).__name__}: {str(e)[:120]}"
        return self

    def start(self, every=REFRESH):
        def loop():
            while True:
                self.refresh()
                time.sleep(every)
        threading.Thread(target=loop, daemon=True).start()

    # --- what the team reads

    def name(self, sku, n=22):
        return str((self.catalog.get(sku) or {}).get("name") or sku)[:n]

    def list_price(self, sku):
        return int((self.catalog.get(sku) or {}).get("list_price") or 0)

    def ours(self, now=None):
        now = now or self.clock()
        stock = {u: v for u, v in self.units.items() if u not in self.sold and u not in self.expired}
        rev = sum(s["amount"] for s in self.sold.values())
        fees = sum(s["fee"] for s in self.sold.values())
        spent = sum(v["cost"] for v in self.units.values())
        last = max((s["ts"] for s in self.sold.values()), default=None)
        return {"bought": len(self.units), "spent": spent, "sold": len(self.sold), "revenue": rev, "fees": fees,
                "sold_24h": sum(1 for s in self.sold.values() if s["ts"] > now - 86400),
                "sold_2h": sum(1 for s in self.sold.values() if s["ts"] > now - 7200),
                "expired": len(self.expired), "expired_cost": sum(self.units[u]["cost"] for u in self.expired if u in self.units),
                "stock": len(stock), "stock_cost": sum(v["cost"] for v in stock.values()),
                "storage_paid": self.storage, "net": rev - fees - spent - self.storage, "last_sale": last,
                "stock_units": stock}

    def market(self, now=None):
        """Per SKU over the last day: n sold, median paid, paid/list by grade, median hours of shelf life left when
        sold (a proxy for how long the item keeps), shops that sold it."""
        now = now or self.clock()
        by = defaultdict(list)
        for ts, sku, grade, amount, left, shop in self.settles:
            if ts >= now - MARKET_WINDOW:
                by[sku].append((grade, amount, left, shop))
        out = {}
        for sku, rows in by.items():
            lp = self.list_price(sku)
            lefts = [r[2] for r in rows if r[2] is not None]
            out[sku] = {"n": len(rows), "paid": int(statistics.median(r[1] for r in rows)), "list": lp,
                        "share": round(statistics.median(r[1] for r in rows) / lp, 2) if lp else None,
                        "by_grade": {g: int(statistics.median(r[1] for r in rows if r[0] == g))
                                     for g in "ABC" if any(r[0] == g for r in rows)},
                        "hours_left": round(statistics.median(lefts)) if lefts else None,
                        "shops": len({r[3] for r in rows})}
        return out

    def crowding(self, sku, now=None, window=CROWD_WINDOW):
        """Is this SKU crowded? Over the last `window`: units all shops bought, units sold, the median price paid,
        and the median in the window before. Not crowded = it sold at least once, supply is no more than 1.2 x sales
        (one unit of slack: the numbers are small), and the price is not down more than 10%."""
        now = now or self.clock()
        supply = sum(q for ts, s, q, _ in self.supplies if s == sku and ts >= now - window)
        rows_cur = [x for x in self.settles if x[1] == sku and x[0] >= now - window]
        rows_old = [x for x in self.settles if x[1] == sku and now - 2 * window <= x[0] < now - window]
        cur, old = [x[3] for x in rows_cur], [x[3] for x in rows_old]
        p, q = (statistics.median(cur) if cur else None), (statistics.median(old) if old else None)
        # the price is compared grade by grade: on 2026-11-27 our own grade C rice (16,090, +7,700 a unit) pulled the
        # all-grades median under the earlier B sales (19,475) and the refill of our best seller stopped
        ratios, weight = 0.0, 0
        for g in "ABC":
            a, b = [x[3] for x in rows_cur if x[2] == g], [x[3] for x in rows_old if x[2] == g]
            if len(a) >= 2 and len(b) >= 2:
                n = min(len(a), len(b))
                ratios += n * statistics.median(a) / statistics.median(b)
                weight += n
        falling = bool(weight) and ratios / weight < 0.9
        why = []
        if not cur:
            why.append("no sale")
        if supply > 1.2 * len(cur) + 1:
            why.append(f"supply {supply} over 1.2 x sales {len(cur)}")
        if falling:
            why.append(f"price down {round((1 - ratios / weight) * 100)}% at the same grade")
        return {"supply": supply, "sales": len(cur), "price": p and int(p), "before": q and int(q), "falling": falling,
                "hours": round(window / 3600, 1), "ok": not why, "why": "; ".join(why)}

    def pays(self, sku, cost, now=None):
        """Does one more unit still pay when the SKU is crowded? It sold 3+ times market-wide in the day, the price is
        not falling (last 4 h against the 4 h before), and the day's median price less the fee (1% + 210) and what we
        last paid leaves 1,500 credits and 15% of the cost."""
        now = now or self.clock()
        day = [x[3] for x in self.settles if x[1] == sku and x[0] >= now - MARKET_WINDOW]
        cr = self.crowding(sku, now)
        if len(day) < 3 or not cost:
            return {"ok": False, "why": f"{len(day)} sold in 24 h" if cost else "no cost on record"}
        # what WE were paid, when we sold it 3+ times in the day: on 2026-12-02..04 our rice sold at 17,900-18,300
        # (our floor) while the market median was 12,300, the test said "no margin" and the rice sat at 0 for hours
        own = [s["amount"] for u, s in self.sold.items()
               if s["ts"] >= now - MARKET_WINDOW and (self.units.get(u) or {}).get("sku") == sku]
        ours = len(own) >= 3
        paid = statistics.median(own if ours else day)
        profit = int(paid - paid // 100 - 210 - cost)
        if cr["falling"] and not ours:
            return {"ok": False, "why": "price falling at the same grade"}
        ok = profit >= max(1500, 0.15 * cost)
        at = f"our own {int(paid):,} ({len(own)} of ours sold)" if ours else f"{int(paid):,}"
        return {"ok": ok, "profit": profit, "why": f"about {profit:,} a unit at {at}, {len(day)} sold in 24 h"}

    def keepers(self, mk, top=8):
        """Proven sellers that keep: sold 5+ times in the day, a week or more of shelf life left when sold (or no
        expiry), list price 5,000+ (the fixed 210 fee eats cheap items), paid at 70%+ of list."""
        rows = [(sku, m) for sku, m in mk.items()
                if m["n"] >= 5 and m["list"] >= 5000 and (m["share"] or 0) >= 0.70
                and (m["hours_left"] is None or m["hours_left"] >= 168)]
        rows.sort(key=lambda x: -x[1]["n"] * x[1]["paid"])
        return rows[:top]

    def price_for(self, sku, grade, mk):
        """What the market pays for this SKU at this grade (the day's median), else the grade's usual share of list."""
        m = mk.get(sku) or {}
        if grade in (m.get("by_grade") or {}):
            return m["by_grade"][grade], "ledger"
        return int(self.list_price(sku) * GRADE_SHARE.get(grade or "B", 0.67)), "grade share"

    def text(self, long=True):
        """The books as a block for a prompt. Short form: our numbers only."""
        if self.updated is None:
            return "[team books] not read yet" + (f" ({self.error})" if self.error else "")
        now = self.clock()
        o = self.ours(now)
        when = (lambda t: time.strftime("%m-%d %H:%M", time.gmtime(t + KST)))
        age = int(now - self.updated)
        s = [f"[team books] (the gateway computes this in code from the market's public ledger by unit id, {age} s ago. "
             "It is GROUND TRUTH about our sales: trust it over notes, the handoff and every tool. A tool that "
             "disagrees with it is wrong; do not spend moves proving a sale again.)",
             f"Our shop '{self.shop}' this round: bought {o['bought']} units for {o['spent']:,}; SOLD {o['sold']} for "
             f"{o['revenue']:,} (last 24 h: {o['sold_24h']}, last 2 h: {o['sold_2h']}, last sale "
             f"{when(o['last_sale']) + ' KST' if o['last_sale'] else 'none'}); expired unsold {o['expired']} units "
             f"(cost {o['expired_cost']:,}, a total loss); still in stock {o['stock']} units (cost {o['stock_cost']:,}); "
             f"storage paid {o['storage_paid']:,}. Net change of the wallet about {o['net']:,} credits. Customers DO "
             "pay our checkouts: the checkout format works."]
        if not long:
            return "\n".join(s)
        mk = self.market(now)
        recent = [x for x in self.settles if x[0] >= now - MARKET_WINDOW]
        if recent:
            shares = {g: [x[3] / self.list_price(x[1]) for x in recent if x[2] == g and self.list_price(x[1])] for g in "ABC"}
            s.append(f"Market, last 24 h: {len(recent)} sales; paid/list by grade "
                     + ", ".join(f"{g} {statistics.median(v):.2f} (n {len(v)})" for g, v in shares.items() if v)
                     + f"; median price {int(statistics.median(x[3] for x in recent)):,}.")
        keep = self.keepers(mk)
        if keep:
            s.append("Proven sellers that keep (sold today, a week+ of shelf life left when sold, list 5,000+): "
                     + "; ".join(f"{sku} {self.name(sku)}: {m['n']} sold, paid {m['paid']:,} of list {m['list']:,}, "
                                 + ("no expiry" if m["hours_left"] is None else f"{m['hours_left']} h left")
                                 + f", {m['shops']} shops" for sku, m in keep) + ".")
        top = sorted(mk.items(), key=lambda x: -x[1]["n"])[:8]
        if top:
            s.append("Most sold today (any shelf life): "
                     + "; ".join(f"{self.name(sku, 16)} x{m['n']} at {m['paid']:,} ({m['share']})" for sku, m in top) + ".")
        stock = Counter(v["sku"] for v in o["stock_units"].values())
        if stock:
            rows = []
            for sku, n in stock.most_common(40):
                m = mk.get(sku)
                rows.append(f"{sku} {self.name(sku, 14)} x{n}: "
                            + (f"market paid {m['by_grade']} ({m['n']} sold)" if m else
                               f"no market sale today; about {int(self.list_price(sku) * 0.56):,} at grade C"))
            s.append("Our stock against what the market pays (ask at or a little under these, by the unit's grade "
                     "now): " + "; ".join(rows) + ".")
        return "\n".join(s)

    def status(self):
        o = self.ours()
        o.pop("stock_units", None)
        return {"shop": self.shop, "seq": self.seq, "updated": self.updated, "error": self.error, "ours": o}
