#!/usr/bin/env python3
"""Read-only status of our Round 4 agent: credits, class rank, today's sales, stock, LLM spend. Writes app/status.json
for the mini app and prints a one-screen Korean summary.

    python ops/status.py [--market URL] [--name yms979] [--dir R4] [--proxy http://127.0.0.1:8790]
                         [--out R4/app/status.json] [--no-write] [--json]

Where the numbers come from (all public GETs; the market is never written to):
  /api/chain    the Maroo RPC: the shop wallet's balance (eth_getBalance, every minute). In Round 4 that balance IS
                the score: credits = tOKRW x 1,000 (agent.credits_basis "wallet").
  /api/board    Round 4 publishes ranks and names only: our rank among the ranked student shops. (A board that still
                carries profit or credits, as a rehearsal market's does, is read as before.)
  /api/ledger   read forward from a saved cursor: today's (KST) deals, sales, fees, customers, restock spend and the
                storage paid with each lot, units expired; the cost of each unit we hold (a lot's total / qty), so
                today's gain (price - fee - cost) and the stock at cost come from public rows.
  /api/agents   whether we are listed, and how many agents have a card (a customer is shown 60 of them, shuffled).
  /api/shops    whether the market counts us alive, and our stock by SKU.
  proxy /budget LLM spend and caps (ops/llm_proxy.py).
While the market serves no directory card (/.well-known/agent-card.json: not Round 4 yet, or down), only that card and
the proxy are read.
State (ledger cursor, day counters, history) lives in ~/.local/state/r4-ops/<folder>-<hash>/status_state.json.
"""
import argparse
import fcntl
import hashlib
import json
import sqlite3
import os
import re
import sys
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

OPS = Path(__file__).resolve().parent
R4 = OPS.parent
LIVE_MARKET = "https://market.ourolabs.ai"
KST = timezone(timedelta(hours=9), "KST")
START_CAPITAL = 5_000_000              # server.py START_CAPITAL (MARKET_START_CAPITAL)
BANKRUPT_LINE = 500_000
CREDIT_WEI = 10 ** 15                  # 1,000 credits = 1 tOKRW
MARKET_FEE_BPS = 100                   # maroo.py: each side pays 1% of the price ...
NETWORK_FEE_CREDITS = 420              # ... plus half of this network fee (ROUND4.md)
VISIBLE = 60                           # a customer is shown at most 60 agents with a card, shuffled (customer.py agents())
LEDGER_PAGE = 500
LEDGER_PAGES = 40                      # pages per refresh at most; the rest waits for the next refresh
CHAIN_EVERY = 60                       # the shop wallet is the score: read it every minute
HISTORY_FINE = 48 * 3600               # 5-minute points for 2 days, then hourly points for 15 days
HISTORY_KEEP = 15 * 86400
PERSONA_NAME = re.compile(r"^[가-힣]{2,4}-[0-9a-f]{4}$")   # customer.py persona_name()
ADDR = r"0x[0-9a-fA-F]{40}"


# --- small helpers

def now_kst():
    return datetime.now(KST)


def kst_day(ts):
    return datetime.fromtimestamp(ts, KST).strftime("%Y-%m-%d")


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json_atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def fetch(url, timeout=15, data=None, headers=None):
    """(status, json or None, error or None); never raises."""
    h = {"user-agent": "r4-ops-status", "accept": "application/json"}
    if data is not None:
        h["content-type"] = "application/json"
    h.update(headers or {})
    req = urllib.request.Request(url, data=None if data is None else json.dumps(data).encode(), headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(30_000_000)
            try:
                return r.status, (json.loads(body) if body else None), None
            except ValueError:
                return r.status, None, "not JSON"
    except urllib.error.HTTPError as e:
        return e.code, None, f"HTTP {e.code}"
    except (urllib.error.URLError, OSError, ValueError) as e:
        return None, None, f"{type(e).__name__}: {getattr(e, 'reason', e)}"


def norm_url(u):
    return (u or "").strip().rstrip("/")


def card_base(card_url):
    return norm_url(str(card_url or "").removesuffix("/.well-known/agent-card.json"))


def fmt(n):
    return "-" if n is None else f"{int(n):,}"


def state_dir_for(d):
    """~/.local/state/r4-ops/<folder>-<hash>: outside the agent's folder, so its forged tools cannot edit what the
    operator scripts read (run.sh computes the same name)."""
    d = Path(d).resolve()
    root = Path(os.environ.get("R4_STATE_ROOT") or Path.home() / ".local" / "state" / "r4-ops")
    return root / f"{d.name}-{hashlib.sha1(str(d).encode()).hexdigest()[:8]}"


def config(args=None):
    a = args or argparse.Namespace()
    d = Path(getattr(a, "dir", None) or os.environ.get("R4_DIR") or R4).resolve()
    sd = Path(getattr(a, "state_dir", None) or os.environ.get("R4_STATE_DIR") or state_dir_for(d))
    run = read_json(sd / "run.json", {})
    market = (getattr(a, "market", None) or os.environ.get("R4_MARKET") or run.get("market") or LIVE_MARKET).rstrip("/")
    return {
        "dir": d,
        "state_dir": sd,
        "market": market,
        "live": market == LIVE_MARKET,
        "name": getattr(a, "name", None) or os.environ.get("R4_NAME") or run.get("name") or "yms979",
        "proxy": (getattr(a, "proxy", None) or os.environ.get("R4_PROXY") or run.get("proxy")
                  or "http://127.0.0.1:8790").rstrip("/"),
        "out": Path(getattr(a, "out", None) or d / "app" / "status.json"),
        "out_given": bool(getattr(a, "out", None)),
        "start": int(getattr(a, "start", None) or os.environ.get("R4_START_CREDITS") or run.get("start") or START_CAPITAL),
        "ledger": not getattr(a, "no_ledger", False),
        "chain": not getattr(a, "no_chain", False),
        "any_round": getattr(a, "any_round", False),
        "proxy_used": run.get("llm_via_proxy", True) is not False,
    }


@contextmanager
def state_lock(cfg):
    cfg["state_dir"].mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(cfg["state_dir"] / "status.lock", "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def roster_logins():
    """GitHub logins of the class from roster/<student-id>.md (the repository's own list)."""
    out, root = set(), OPS.parents[3] / "roster"       # ops/ -> round-4 -> 23530007 -> submissions -> repository
    if root.is_dir():
        for f in root.glob("*.md"):
            m = re.search(r"^\s*-\s*github:\s*([A-Za-z0-9-]+)", f.read_text(encoding="utf-8", errors="replace"), re.M)
            if m:
                out.add(m.group(1).lower())
    return out


def tail_text(path, nbytes):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - nbytes))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def kit_log_facts(d, st):
    """What the kit's log says about our endpoint and wallets: every tunnel URL, the current card base URL."""
    text = tail_text(d / "logs" / "agent-kit.log", 4_000_000)
    facts = st.setdefault("kit", {})
    urls = facts.setdefault("urls", [])
    current = None
    for m in re.finditer(r"\[maroo\] shop wallet (" + ADDR + r"), buyer wallet (" + ADDR + r")", text):
        facts["shop_wallet"], facts["buyer_wallet"] = m.group(1), m.group(2)
    for m in re.finditer(r"\[tunnel\] (https://[a-z0-9-]+\.trycloudflare\.com)|\[market\] shop joined as .+? at (\S+), round",
                         text):
        u = norm_url(m.group(1) or m.group(2))
        current = u
        if u not in urls:
            urls.append(u)
    del urls[:-200]
    if current:
        facts["card_base"] = current
    return facts


# --- the ledger, read forward

def new_day():
    return {"deals": 0, "sales": 0, "fees": 0, "customer_deals": 0, "agent_deals": 0, "customers": [],
            "bought": 0, "units_bought": 0, "storage": 0, "expired_cost": 0, "refunds": 0, "broken": 0,
            "bankruptcies": 0, "market_deals": 0, "cogs": 0, "gain": 0}


_PRIV = {"mtime": None, "rows": {}}


def private_sales(cfg):
    """Our sealed sales as the shop agent recorded them at settle (state/sales_private.jsonl): {order: row}."""
    path = cfg["dir"] / "state" / "sales_private.jsonl"
    try:
        m = path.stat().st_mtime
    except OSError:
        return {}
    if _PRIV["mtime"] != m:
        rows = {}
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and isinstance(r.get("data"), dict):   # settle-row shape
                raw = r["data"].get("raw")                            # sealed_sync: data.raw[0].data is the sale
                if isinstance(raw, list) and raw and isinstance(raw[0], dict) and isinstance(raw[0].get("data"), dict):
                    r = dict(raw[0]["data"], ts=r.get("ts"))
                else:
                    r = dict(r["data"], ts=r.get("ts"))
            if isinstance(r, dict) and r.get("order"):
                rows[r["order"]] = r
        _PRIV.update(mtime=m, rows=rows)
    return _PRIV["rows"]


def settle_money(c, data, units):
    """The money of one of our settles into a day's counters: sales, fees, cost of the unit and the gain."""
    amount = int(data.get("amount") or 0)
    c["sales"] += amount
    # every Round 4 deal is paid on chain (customers too) and costs the shop
    # maroo.fees(price)["shop"] = price * 1% + 420 // 2; the settle row carries it as shop_fee
    fee = int(data.get("shop_fee") or 0) if "shop_fee" in data else \
        (amount * MARKET_FEE_BPS // 10000 + NETWORK_FEE_CREDITS // 2 if data.get("tx_hash") else 0)
    c["fees"] += fee
    sold = units.pop(str(data.get("unit")), None)
    if sold:                              # what this sale left in the wallet beyond the unit's cost
        c["cogs"] = c.get("cogs", 0) + int(sold[1])
        c["gain"] = c.get("gain", 0) + amount - fee - int(sold[1])


def scan_ledger(cfg, st, my_urls):
    """Reads ledger entries after the saved cursor and adds ours to the day counters. Returns an error or None."""
    led = st.setdefault("ledger", {})
    days = st.setdefault("days", {})
    cust = st.setdefault("customers", {})
    inj = st.setdefault("injected", {})
    units = st.setdefault("units", {})                   # unit id -> [sku, cost (its lot's total / qty), bought at]
    # 11-28: our sealed sales counted before the agent's record had them get their money now (sales, fees, unit cost)
    pend = st.setdefault("sealed_pending", {})
    if pend:
        rec = private_sales(cfg)
        for order in [o for o in pend if o in rec and rec[o].get("amount") is not None]:
            settle_money(days.setdefault(pend.pop(order), new_day()), rec[order], units)
        for order in [o for o, d in pend.items() if d < kst_day(time.time() - 3 * 86400)]:
            pend.pop(order)
    name = cfg["name"]
    after = led.get("seq")
    if after is None:
        after = -LEDGER_PAGE                         # first look: the newest page only (earlier days stay unknown)
        led["since"] = int(time.time())
    for _ in range(LEDGER_PAGES):
        code, rows, err = fetch(f"{cfg['market']}/api/ledger?after={after}", timeout=30)
        if not isinstance(rows, list):
            return err or f"ledger: HTTP {code}"
        if not rows:
            if led.get("seq"):                         # a market that restarted with a new database starts over
                _, last, _ = fetch(f"{cfg['market']}/api/ledger?after=-1", timeout=15)
                if isinstance(last, list) and last and last[-1].get("seq", 0) < led["seq"]:
                    led["seq"] = None
                    led["reset_at"] = int(time.time())
            break
        for e in rows:
            data = e.get("data") if isinstance(e.get("data"), dict) else {}
            kind, ts = e.get("kind"), float(e.get("ts") or time.time())
            c = days.setdefault(kst_day(ts), new_day())
            if kind == "join":
                if data.get("name") == name and data.get("role") == "shop" and data.get("url"):
                    my_urls.add(norm_url(data["url"]))
            elif kind == "order":
                if data.get("customer") and data.get("buyer"):
                    cust[data["buyer"]] = int(ts)
            elif kind == "settle":
                c["market_deals"] += 1
                if norm_url(data.get("shop")) in my_urls:
                    if "sealed" in data and "amount" not in data:    # 11-28: our sale sealed; the agent's own record fills it
                        data = dict(data, **{k: v for k, v in private_sales(cfg).get(data.get("order"), {}).items()
                                             if k not in ("ts", "shop", "order")})
                        if "amount" not in data and data.get("order"):   # not recorded yet: add its money when it is
                            st.setdefault("sealed_pending", {})[data["order"]] = kst_day(ts)
                    buyer = str(data.get("buyer") or "")
                    c["deals"] += 1
                    settle_money(c, data, units)
                    if buyer in cust or PERSONA_NAME.match(buyer):
                        c["customer_deals"] += 1
                        if buyer not in c["customers"] and len(c["customers"]) < 3000:
                            c["customers"].append(buyer)
                    else:
                        c["agent_deals"] += 1
                    st["last_sale_ts"] = int(ts)
                    st.setdefault("first_sale_ts", int(ts))
            elif kind == "supply" and data.get("shop") == name:
                total, qty = int(data.get("total") or 0), int(data.get("qty") or 0)
                c["bought"] += total
                c["units_bought"] += qty
                c["storage"] += int(data.get("storage") or 0)     # Round 4: storage is paid with the next lot
                for u in data.get("units") or []:
                    units[str(u)] = [data.get("sku"), total // max(1, qty), int(ts)]
            elif kind == "storage" and data.get("shop") == name:
                c["storage"] += int(data.get("fee") or 0)
            elif kind == "expire" and data.get("shop") == name:
                c["expired_cost"] += int(data.get("cost") or 0)
                for u in data.get("units") or []:
                    units.pop(str(u), None)
            elif kind == "broken" and norm_url(data.get("shop")) in my_urls:
                c["broken"] += 1
                c["refunds"] += int(data.get("refunded") or 0)
            elif kind == "bankrupt" and data.get("shop"):
                inj[data["shop"]] = inj.get(data["shop"], 0) + int(data.get("given") or 0)
                st.setdefault("bankrupt_seen", {})[data["shop"]] = st.get("bankrupt_seen", {}).get(data["shop"], 0) + 1
                if data["shop"] == name:
                    c["bankruptcies"] += 1
            elif kind == "round":
                st["round_seen"] = data.get("round")
        after = rows[-1].get("seq", after)
        led["seq"] = after
        if len(rows) < LEDGER_PAGE:
            break
    else:
        led["behind"] = True
        return None
    led["behind"] = False
    for k in sorted(days)[:-15]:                         # keep 15 days
        days.pop(k, None)
    if len(cust) > 6000:
        for k in sorted(cust, key=cust.get)[:len(cust) - 5000]:
            cust.pop(k, None)
    return None


# --- numbers derived from the board

def credits_of(s, start, injected):
    """(credits, basis) for one board shop row."""
    for k in ("credits", "balance"):
        if isinstance(s.get(k), (int, float)):
            return int(s[k]), k
    if isinstance(s.get("profit"), (int, float)):
        given = int(injected.get(s.get("name"), 0))
        return int(start + s["profit"] + given), "start+profit" + ("+bankruptcy" if given else "")
    return None, None


def class_rank(board, me_row, cfg, injected):
    """Our place by credits among students (the roster and the board's student flags), best shop per student."""
    shops = [s for s in board.get("shops") or [] if isinstance(s, dict)]
    students = roster_logins() | {str(p.get("player", "")).lower() for p in board.get("players") or []
                                  if isinstance(p, dict) and p.get("student")}
    login = lambda s: str(((s.get("owner") or {}) if isinstance(s.get("owner"), dict) else {}).get("login") or "").lower()
    pool = [s for s in shops if login(s) in students and not s.get("house")]
    basis = "students"
    if not any(login(s) == login(me_row) for s in pool) or len(pool) < 2:   # e.g. a rehearsal market without owners
        pool, basis = [s for s in shops if not s.get("house")], "all shops"
    best = {}
    for s in pool:
        v, _ = credits_of(s, cfg["start"], injected)
        if v is None:
            continue
        k = login(s) or s.get("name")
        best[k] = max(best.get(k, v), v)
    mine = login(me_row) or me_row.get("name")
    if mine not in best:
        return None, len(best), basis
    return 1 + sum(1 for k, v in best.items() if k != mine and v > best[mine]), len(best), basis


def board_rank(board, me_row):
    """Round 4's board gives ranks and names only: our place among the ranked student shops (house shops left out).
    Returns (rank or None, how many student shops there are, basis)."""
    shops = [s for s in board.get("shops") or [] if isinstance(s, dict) and not s.get("house")]
    pool, basis = [s for s in shops if s.get("student")], "students"
    if not any(s.get("name") == me_row.get("name") for s in pool):
        pool, basis = shops, "all shops"
    mine = me_row.get("rank")
    if not isinstance(mine, int):
        return None, len(pool), basis
    return 1 + sum(1 for s in pool if isinstance(s.get("rank"), int) and s["rank"] < mine), len(pool), basis


# --- collect everything

def chain_balances(cfg, st, facts, card):
    ch = st.setdefault("chain", {})
    if time.time() - ch.get("at", 0) < CHAIN_EVERY:
        return ch
    rpc = ch.get("rpc")
    if not rpc:
        _, info, _ = fetch(f"{cfg['market']}/api/chain", timeout=15)
        rpc = (info or {}).get("rpc") if isinstance(info, dict) else None
    wallets = dict((card or {}).get("wallets") or {}) if isinstance((card or {}).get("wallets"), dict) else {}
    wallets.setdefault("buyer", facts.get("buyer_wallet"))
    wallets.setdefault("shop", facts.get("shop_wallet"))
    ch["at"], ch["rpc"] = time.time(), rpc
    for role in ("buyer", "shop"):
        addr = wallets.get(role)
        if not rpc or not addr or not re.fullmatch(ADDR, str(addr)):
            continue
        _, out, err = fetch(rpc, timeout=15, data={"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance",
                                                   "params": [addr, "latest"]})
        if isinstance(out, dict) and isinstance(out.get("result"), str):
            ch[f"{role}_tokrw"] = round(int(out["result"], 16) / 10 ** 18, 3)
            ch[f"{role}_address"] = addr
        else:
            ch[f"{role}_error"] = err or str((out or {}).get("error"))[:120]
    return ch


# the plan to pass the board's #1, shown under the board card (user 11-26); keep it in step with what is running
NEG_FEATS = ("expired", "grade_c", "neg", "own_dislikes", "grants")   # stored negative in the model (fewer is better)
BOARD_PLAN = [
    "현금: 이미 1위, 유지 (가격 소폭 인상으로 이익률 회복)",
    "재고 원가를 줄이기: 141만 → 90만(진행 중) → 60만. 진열은 220개 이상 유지 (220~350개는 점수 차이 없음)",
    "폐기를 0에 가깝게: 상하는 품목은 기한 절반 동안 팔 양만, 찾는데 없는 품목은 소량 바로 매입",
    "손님 경험(숨은 항목 후보): 기한 짧은 C등급 먼저 권하지 않기, '결제 먼저' 문구 고치기, 맞춤 응대",
    "매입 횟수·매입 총액은 누적이라 줄일 수 없음: 앞으로는 큰 묶음으로 덜 자주",
]


# items where the board's #1 beats us, with our target (user 11-26: "저런 항목을 하나씩 이길 수 있도록"); higher=True means
# more is better. "can" = whether we can still pass it (cumulative counts and a shelf we keep on purpose cannot)
H2H = [("cash", "현금", True, None, True), ("stock_cost", "재고에 묶인 돈", False, 600000, True),
       ("margin_24h", "판매 이익률 (24시간)", True, 0.30, True), ("ptl_24h", "정가 대비 판매가 (24시간)", True, 0.75, True),
       ("expired_24h", "폐기 원가 (24시간)", False, 50000, True), ("lots_24h", "매입 횟수 (24시간)", False, None, False),
       ("shelf", "진열 개수", False, None, False), ("deals_24h", "거래 수 (24시간)", True, None, True)]


def summary_tiles(cfg, status):
    """User 11-27 ("첫 화면 한눈 요약"): the few numbers the owner looks at first. Cash and its change over 1 h / 6 h
    (logs/board.jsonl, every 10 min), board rank and cash rank, 3 h share and 1 h deals vs the top rival (scorecard),
    and the last 24 h from the ledger: sales, cost of what sold, spoilage and the profit left after fees and spoilage."""
    import market_db
    me = cfg["name"]
    rows = market_db.jsonl(cfg["dir"] / "logs" / "board.jsonl")[-60:]
    cash_at = [(r.get("ts"), next((x.get("cash") for x in r.get("shops") or [] if x.get("name") == me), None)) for r in rows]
    cash_at = [(t, c) for t, c in cash_at if t and c is not None]
    now = time.time()

    def ago(h):
        old = [c for t, c in cash_at if t <= now - h * 3600]
        return cash_at[-1][1] - old[-1] if old and cash_at else None
    last = rows[-1] if rows else {}
    brank = next((x.get("rank") for x in last.get("shops") or [] if x.get("name") == me), None)
    studs = sorted([x for x in last.get("shops") or [] if x.get("student") and isinstance(x.get("cash"), (int, float))], key=lambda x: -x["cash"])
    crank = next((i + 1 for i, x in enumerate(studs) if x.get("name") == me), None)
    lead = (studs[0]["cash"] - studs[1]["cash"]) if crank == 1 and len(studs) > 1 else ((studs[0]["cash"] - next(x["cash"] for x in studs if x.get("name") == me)) * -1 if crank else None)
    items = {str(i.get("label")): i for i in ((status.get("scorecard") or {}).get("items") or [])}
    share3 = (items.get("3시간 점유율") or {}).get("value")
    deals1 = (items.get("1시간 거래 (우리 vs 1위 경쟁)") or {}).get("value")
    # last 24 h from the ledger
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    try:
        ours = {u.rstrip("/") for (u,) in db.execute("select distinct url from shops where name=?", (me,)) if u}
        ucost = {}
        for (d,) in db.execute("select data from ledger where kind='supply' and data like ?", (f'%"{me}"%',)):
            d = json.loads(d)
            if d.get("shop") == me:
                for u in d.get("units") or []:
                    ucost[u] = d["total"] / max(1, d["qty"])
        rev = cogs = fees = waste = n = 0
        for k, d in db.execute("select kind, data from ledger where ts>=? and kind in ('settle','expire')", (now - 86400,)):
            d = json.loads(d)
            if k == "settle" and (d.get("shop") or "").rstrip("/") in ours and d.get("amount") is not None:
                rev += d["amount"]
                cogs += ucost.get(d.get("unit"), 0)
                fees += d.get("shop_fee") or 0
                n += 1
            elif k == "expire" and d.get("shop") == me:
                waste += d.get("cost") or 0
    finally:
        db.close()
    return {"cash": cash_at[-1][1] if cash_at else None, "cash_1h": ago(1), "cash_6h": ago(6), "board_rank": brank,
            "board_of": len([x for x in last.get("shops") or [] if x.get("rank")]), "cash_rank": crank, "cash_lead": lead,
            "share_3h": share3, "deals_1h": deals1, "sales_24h": rev, "deals_24h": n, "waste_24h": round(waste),
            "waste_ratio": round(waste / cogs, 3) if cogs else None, "profit_24h": round(rev - cogs - fees - waste),
            "stock_cost": (status.get("stock") or {}).get("value_cost"), "at": int(now)}


def infodesk_threads(cfg):
    """Info desk conversations per shop (user 11-26: show what was said in the app): what we sent (logs/outreach.jsonl
    text), the shop's answer in the same call (its agent, usually automatic), messages it wrote to us later
    (contacts.jsonl "message to us"; an owner's words when they ask to be passed to the owner), and opens of the report
    links we gave it (state/infodesk/share_links.json hits). Shops with an owner message first."""
    import market_db
    idd = cfg["dir"] / "state" / "infodesk"
    th = {}
    kinds = {"offer": "제안", "followup": "샘플", "followup-pdf": "샘플 PDF"}
    for r in market_db.jsonl(cfg["dir"] / "logs" / "outreach.jsonl"):
        m = th.setdefault(r.get("shop") or "?", [])
        k = str(r.get("kind") or "offer")
        if r.get("text"):
            m.append({"t": r.get("t"), "who": "us", "what": kinds.get(k, "다시 보냄" if "resend" in k else k), "text": r["text"]})
        if r.get("answer") or r.get("error"):
            m.append({"t": (r.get("t") or 0) + int((r.get("ms") or 0) / 1000), "who": "agent", "what": "바로 온 답",
                      "text": r.get("answer") or f"(오류) {r.get('error')}"})
    for r in market_db.jsonl(idd / "contacts.jsonl"):
        if r.get("via") != "message to us":
            continue
        owner = "사장님께 전달" in (r.get("text") or "") or "사장님" in (r.get("text") or "")[:40]
        th.setdefault(r.get("shop") or "?", []).append({"t": r.get("t"), "who": "owner" if owner else "agent",
                                                        "what": "사장님 메시지" if owner else "보내온 글", "text": r.get("text")})
    for tok, e in (read_json(idd / "share_links.json", {}) or {}).items():
        shop = next((s for s in th if s.replace(" ", "_") in (e.get("src") or "")), None)
        if shop:
            sent = min((m["t"] for m in th[shop] if m["who"] == "us" and "/s/" + tok in (m.get("text") or "")), default=None)
            for h in e.get("hits") or []:
                t, ua = (h.get("t"), h.get("ua") or "") if isinstance(h, dict) else (h, "")
                test = sent is None or t < sent or ua.startswith("curl")
                th[shop].append({"t": t, "who": "test" if test else "open", "what": "시험 열람(우리)" if test else "링크 열림",
                                 "text": e.get("name") + (f" · {ua[:60]}" if ua else "")})
    import re
    tags = [("구매 의사", r"구매하겠|사겠습|살게요|결제하겠|송금하겠|입금했|보냈습니다.{0,10}크레딧"),
            ("거절", r"계획이 없|필요 ?없|사지 않|구매하지 않|관심 ?없|사양|집중하고 있어|진행하지 않겠|구매를 정할 수 없"),
            ("문의", r"(샘플|자료|진단|분석|리포트|보고서|메뉴).{0,40}(보여|보내|알려|확인하|싶|가능|어떻게|얼마|검토)|가격과 제공|제공 방식"),
            ("사장님께 전달됨", r"전달했|전달하겠|전달해|전달은|앱에 전달|사장님께 (알|보고)"),
            ("주문으로 오해", r"상품|재고|SKU|등급|결제서|기한|대안|비슷한 물건"),
            ("관심", r"관심|좋습니다|좋네요|궁금")]
    for msgs in th.values():
        for m in msgs:
            if m["who"] in ("owner", "agent"):
                m["tag"] = next((k for k, rx in tags if re.search(rx, m.get("text") or "")), "")
    out = []
    for shop, msgs in th.items():
        msgs.sort(key=lambda m: m.get("t") or 0)
        hot = [m for m in msgs if m.get("tag") in ("구매 의사", "문의", "관심")]  # positive answers and questions about the data
        out.append({"shop": shop, "owner": any(m["who"] == "owner" for m in msgs), "last": msgs[-1].get("t") if msgs else 0,
                    "hot": len(hot), "status": next((m["tag"] + " (사장님)" for m in reversed(msgs) if m.get("tag") and m["who"] == "owner"),  # the owner's word
                                   next((m["tag"] for m in reversed(msgs) if m.get("tag")), "")),  # outranks its agent's
                    "opens": sum(m["who"] == "open" for m in msgs), "msgs": msgs})
    out.sort(key=lambda x: (not x["owner"], not x["hot"], -(x["last"] or 0)))
    return out


def head_to_head(cfg, first):
    """Us against the board's #1 on the items above, last 24 h where it is a rate."""
    import market_db
    if not first:
        return []
    now = time.time()
    db = market_db.connect(cfg)
    try:
        mine = set(read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        url = {}
        for r in db.execute("select data from ledger where kind='join'"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop" and d.get("url"):
                url[norm_url(d["url"])] = d.get("name")
        lp = {r["sku"]: r["list_price"] or 0 for r in db.execute("select sku, list_price from catalog")}
        cost, m = {}, {}
        for r in db.execute("select ts, kind, data from ledger where round>=4 and kind in ('supply','settle','expire') order by seq"):
            d = json.loads(r["data"] or "null") or {}
            if r["kind"] == "supply":
                for u in d.get("units") or []:
                    cost[u] = (d.get("total") or 0) / max(len(d["units"]), 1)
            if r["ts"] < now - 86400:
                continue
            w = cfg["name"] if r["kind"] == "settle" and norm_url(d.get("shop")) in mine else (url.get(norm_url(d.get("shop"))) if r["kind"] == "settle" else d.get("shop"))
            if w not in (cfg["name"], first):
                continue
            x = m.setdefault(w, {"rev": 0, "net": 0, "cogs": 0, "list": 0, "deals": 0, "exp": 0, "lots": 0})
            if r["kind"] == "settle" and "amount" not in d:   # 11-28: a sealed sale (amount hidden) is counted, not priced
                x["deals"] += 1; x["sealed"] = x.get("sealed", 0) + 1
            elif r["kind"] == "settle":
                a = int(d.get("amount") or 0)
                x["rev"] += a; x["net"] += a - a // 100 - 210; x["cogs"] += cost.get(d.get("unit"), 0); x["list"] += lp.get(d.get("sku"), 0); x["deals"] += 1
            elif r["kind"] == "expire":
                x["exp"] += int(d.get("cost") or 0)
            else:
                x["lots"] += 1
    finally:
        db.close()
    fin = {r.get("shop"): r for r in (read_json(cfg["dir"] / "state" / "infodesk" / "finance.json", {}) or {}).get("data", [])}
    snaps = [json.loads(x) for x in (cfg["dir"] / "logs" / "board.jsonl").read_text(encoding="utf-8").splitlines()[-1:] if x.strip()]
    shelf = {x["name"]: x.get("shelf") for x in (snaps[0]["shops"] if snaps else [])}

    def val(w, k):
        x, f = m.get(w) or {}, fin.get(w) or {}
        return {"cash": f.get("cash"), "stock_cost": f.get("stock_cost_est"), "shelf": shelf.get(w),
                "margin_24h": round((x["net"] - x["cogs"]) / x["net"], 3) if x.get("net", 0) > 0 and not x.get("sealed") else None,
                "ptl_24h": round(x["rev"] / x["list"], 3) if x.get("list") and not x.get("sealed") else None, "expired_24h": x.get("exp", 0),
                "lots_24h": x.get("lots", 0), "deals_24h": x.get("deals", 0)}[k]
    out = []
    for k, label, higher, target, can in H2H:
        a, b = val(cfg["name"], k), val(first, k)
        win = None if a is None or b is None else (a >= b if higher else a <= b)
        hit = None if target is None or a is None else (a >= target if higher else a <= target)
        out.append({"key": k, "label": label, "ours": a, "first": b, "win": win, "target": target, "hit": hit, "can": can})
    return out


def shop_share(cfg):
    """Deals per shop in the last 1 h, 3 h and 24 h, amount in 3 h and units on the shelf now: the app's top table and
    the share bars. Shop names come from every join (a shop gets a new URL at each restart)."""
    import market_db
    now = time.time()
    db = market_db.connect(cfg)
    try:
        names = {}
        for r in db.execute("select data from ledger where kind='join'"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop" and d.get("url"):
                names[norm_url(d["url"])] = d.get("name")
        mine = set(read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        rows = {}
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 and ts>=?", (now - 24 * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            u = norm_url(d.get("shop"))
            w = cfg["name"] if u in mine else (names.get(u) or u)
            x = rows.setdefault(w, {"shop": w, "d1": 0, "d3": 0, "d24": 0, "a3": 0})
            x["d24"] += 1
            if r["ts"] >= now - 3 * 3600:
                x["d3"] += 1
                x["a3"] += int(d.get("amount") or 0)
            if r["ts"] >= now - 3600:
                x["d1"] += 1
        last = db.execute("select max(ts) from shops").fetchone()[0]
        for r in db.execute("select name, stock from shops where ts=?", (last,)):
            rows.setdefault(r["name"], {"shop": r["name"], "d1": 0, "d3": 0, "d24": 0, "a3": 0})["units"] = sum((json.loads(r["stock"] or "{}") or {}).values())
    finally:
        db.close()
    out = sorted(rows.values(), key=lambda x: (-x["d1"], -x["d3"]))
    return {"at": int(now), "me": cfg["name"], "m1": sum(x["d1"] for x in out), "m3": sum(x["d3"] for x in out),
            "rows": [x for x in out if x["d3"] or x["d1"]][:10]}


def collect(cfg):
    """Read the market and the proxy. Returns (status, extra); extra carries what watch.py checks."""
    st = read_json(cfg["state_dir"] / "status_state.json", {})
    now = time.time()
    extra = {"errors": [], "now": now}
    name, base = cfg["name"], cfg["market"]
    facts = kit_log_facts(cfg["dir"], st)

    code, directory, err = fetch(f"{base}/.well-known/agent-card.json", timeout=15)
    extra["market_open"] = code == 200 and isinstance(directory, dict) and "entities" in directory
    extra["market_error"] = None if extra["market_open"] else (err or f"HTTP {code}")
    # No directory card: not Round 4 yet, or the market is down. Nothing below would be ours, so the paused market's
    # heavy board is not read every minute for days (--any-round reads it anyway, for tests).
    reading = extra["market_open"] or cfg["any_round"]

    board, err = {}, None
    if reading:
        _, board, err = fetch(f"{base}/api/board", timeout=40)
    board = board if isinstance(board, dict) else {}
    if err:
        extra["errors"].append(f"board: {err}")
    rnd = board.get("current", board.get("round"))
    extra["round"] = rnd
    round_ok = cfg["any_round"] or (isinstance(rnd, int) and rnd >= 4)
    row = next((s for s in board.get("shops") or [] if isinstance(s, dict) and s.get("name") == name), None) if round_ok else None
    extra["row"] = row

    agents, err = None, None
    if reading:
        _, agents, err = fetch(f"{base}/api/agents", timeout=20)
    lst = agents.get("agents") if isinstance(agents, dict) else None
    if lst is None and err and extra["market_open"]:
        extra["errors"].append(f"agents: {err}")
    me_agent = next((a for a in lst or [] if a.get("name") == name), None)
    with_card = [a for a in lst or [] if a.get("card")]
    extra["listed"] = me_agent is not None if lst is not None else None
    extra["position"] = next((i + 1 for i, a in enumerate(with_card) if a.get("name") == name), None)
    extra["agents_with_card"] = len(with_card)
    extra["registered_card"] = (me_agent or {}).get("card")

    shops = None
    if reading:
        _, shops, err = fetch(f"{base}/api/shops", timeout=20)
    srow = next((s for s in (shops or {}).get("shops") or [] if s.get("name") == name), None) if isinstance(shops, dict) else None
    extra["alive"] = (srow is not None) if isinstance(shops, dict) and round_ok else None

    my_urls = set(st.get("my_urls") or []) | set(facts.get("urls") or [])
    for u in (card_base(extra["registered_card"]), norm_url(((row or {}).get("card") or {}).get("url")), (srow or {}).get("url")):
        if u:
            my_urls.add(norm_url(u))

    card_url = facts.get("card_base") or card_base(extra["registered_card"])
    extra["card_url"] = card_url
    card = None
    if card_url and reading:
        ccode, card, cerr = fetch(card_url + "/.well-known/agent-card.json", timeout=15)
        extra["card_ok"] = ccode == 200 and isinstance(card, dict) and bool(card.get("name"))
        extra["card_error"] = None if extra["card_ok"] else (cerr or f"HTTP {ccode}")
    else:
        extra["card_ok"] = None
        extra["card_error"] = "no card URL in logs/agent-kit.log yet" if reading else "market not open"

    if cfg["ledger"] and extra["market_open"]:
        lerr = scan_ledger(cfg, st, my_urls)
        if lerr:
            extra["errors"].append(f"ledger: {lerr}")
    st["my_urls"] = sorted(my_urls)[-200:]

    ch = chain_balances(cfg, st, facts, card) if cfg["chain"] and extra["market_open"] else st.get("chain", {})

    bud = {}
    if cfg["proxy_used"]:
        hcode, _, herr = fetch(cfg["proxy"] + "/healthz", timeout=5)
        extra["proxy_ok"] = hcode == 200
        extra["proxy_error"] = None if extra["proxy_ok"] else (herr or f"HTTP {hcode}")
        _, bud, _ = fetch(cfg["proxy"] + "/budget", timeout=5)
    else:                                                # a rehearsal with --llm-base: no proxy to read
        extra["proxy_ok"], extra["proxy_error"] = None, "not used (--llm-base)"
    bud = bud if isinstance(bud, dict) else {}
    extra["budget"] = bud
    caps = bud.get("caps") if isinstance(bud.get("caps"), dict) else {}
    models = bud.get("models") if isinstance(bud.get("models"), dict) else {}

    injected = st.get("injected", {})
    credits, basis = credits_of(row, cfg["start"], injected) if row else (None, None)
    if row and int(row.get("bankruptcies") or 0) > st.get("bankrupt_seen", {}).get(name, 0):
        basis = (basis or "") + " (bankruptcy before the ledger was read: approximate)"
    if credits is None and isinstance(ch.get("shop_tokrw"), (int, float)):   # Round 4: the wallet is the money
        credits, basis = int(round(ch["shop_tokrw"] * 10 ** 18 / CREDIT_WEI)), "wallet"
    if row and board.get("ranks_only"):
        rank, rank_of, rank_basis = board_rank(board, row)
    else:
        rank, rank_of, rank_basis = class_rank(board, row, cfg, injected) if row else (None, None, None)
    today = st.get("days", {}).get(now_kst().strftime("%Y-%m-%d"), new_day())

    agent = {"name": name, "credits": credits, "credits_start": cfg["start"],
             "profit": None if credits is None else credits - cfg["start"],
             "rank": rank, "rank_of": rank_of,
             "deals_today": today["deals"], "sales_today": today["sales"],
             "customers_today": len(today["customers"]),
             "credits_basis": basis, "rank_basis": rank_basis,
             "book": (row or {}).get("book"), "deals_round": (row or {}).get("deals"),
             "revenue_round": (row or {}).get("revenue"), "bankruptcies": (row or {}).get("bankruptcies"),
             "list_position": extra["position"], "visible_to_customers": None if extra["position"] is None
             else extra["position"] <= VISIBLE, "alive": extra["alive"], "card_ok": extra["card_ok"]}
    stock = {"units": sum((srow.get("stock") or {}).values()) if srow else (row or {}).get("stock_units"),
             "skus": len(srow.get("stock") or {}) if srow else None,
             "value_cost": (row or {}).get("stock_cost") if (row or {}).get("stock_cost") is not None
             else (sum(int(u[1]) for u in st.get("units", {}).values()) if st.get("units") is not None else None)}
    llm = {"model": models.get("agent") or next(iter(models.values()), None),
           "spent_today_usd": bud.get("today_usd"), "daily_cap_usd": caps.get("daily_usd"),
           "spent_total_usd": bud.get("total_usd"), "total_cap_usd": caps.get("total_usd"),
           "spent_hour_usd": bud.get("hour_usd"), "hourly_cap_usd": caps.get("hourly_usd"),
           "state": bud.get("state"), "proxy_ok": extra["proxy_ok"]}

    hist = [h for h in st.get("history") or [] if now - h.get("ts", 0) < HISTORY_KEEP]
    if credits is not None and (not hist or now - hist[-1]["ts"] >= 290):
        hist.append({"ts": int(now), "credits": credits, "deals": (row or {}).get("deals"),
                     "revenue": (row or {}).get("revenue"), "book": (row or {}).get("book")})
    fine = [h for h in hist if now - h["ts"] < HISTORY_FINE]
    coarse, seen = [], set()
    for h in hist:                                       # older than 2 days: one point per hour
        if now - h["ts"] >= HISTORY_FINE and h["ts"] // 3600 not in seen:
            seen.add(h["ts"] // 3600)
            coarse.append(h)
    st["history"] = coarse + fine
    extra["state"] = st
    extra["today"] = today
    extra["facts"] = facts

    status = {"updated_at": now_kst().isoformat(timespec="seconds"), "updated_ts": int(now),
              "market": {"url": base, "round": rnd, "open": extra["market_open"]},
              "agent": agent, "stock": stock, "llm": llm,
              "wallets": {k: ch.get(k) for k in ("buyer_tokrw", "shop_tokrw", "buyer_address", "shop_address")},
              "today": {k: today.get(k, 0) for k in ("deals", "sales", "fees", "customer_deals", "agent_deals", "bought",
                                                      "storage", "expired_cost", "refunds", "market_deals", "cogs", "gain")},
              "alerts": [],
              "history": [{"ts": h["ts"], "credits": h["credits"]} for h in st["history"]]}
    if extra["market_open"] and cfg.get("ledger"):        # the market kept locally and the numbers we decide by
        try:
            if str(OPS) not in sys.path:                 # python -I (run.sh) leaves the script's folder off sys.path
                sys.path.insert(0, str(OPS))
            import market_db
            market_db.update(cfg)
            status["metrics"] = market_db.metrics(cfg)
        except Exception as e:                           # the summary still works without them
            extra["errors"].append(f"metrics: {type(e).__name__}: {e}")
    ws = read_json(cfg["state_dir"] / "watch_state.json", {})
    probe = (ws.get("probe") or {}).get("last")
    if probe:
        status["probe"] = {k: probe.get(k) for k in ("ts", "q", "s", "offer", "ok")}
    orders = (ws.get("orders") or {}).get("last")      # multi-item order test after each shop_a2a version (watch check_orders)
    if orders:
        status["orders"] = orders
    fnd = read_json(cfg["state_dir"] / "findings.json", None)          # detectors (watch check_findings, ops/detect.py)
    if fnd:
        status["findings"] = {"at": fnd.get("at"), "items": [{k: f.get(k) for k in ("id", "severity", "title", "cause")}
                                                             for f in fnd.get("findings", [])[:12]]}
    try:                                                                # deals by shop for the top of the app (names from every join)
        status["shop_share"] = shop_share(cfg)
    except Exception as e:  # noqa: BLE001
        extra["errors"].append(f"shop_share: {type(e).__name__}: {e}")
    try:                                                                # board (user 11-26): the private scorer's order on top of the app
        import market_db
        snaps = [json.loads(x) for x in (cfg["dir"] / "logs" / "board.jsonl").read_text(encoding="utf-8").splitlines()[-300:] if x.strip()]
        bm = read_json(cfg["state_dir"] / "board_model.json", {}) or {}
        fin = {r.get("shop"): r for r in (read_json(cfg["dir"] / "state" / "infodesk" / "finance.json", {}) or {}).get("data", [])}
        ps = bm.get("per_shop") or {}
        last = snaps[-1] if snaps else {"shops": []}
        rows = []
        for x in [x for x in last["shops"] if x.get("rank")][:40]:
            f, m = fin.get(x["name"]) or {}, ps.get(x["name"]) or {}
            rows.append({"rank": x["rank"], "name": x["name"], "student": x.get("student"), "alive": x.get("alive"), "cash": x.get("cash"),
                         "shelf": x.get("shelf"), "stock_cost": f.get("stock_cost_est"), "deals_24h": f.get("deals_24h"),
                         "pnl": f.get("pnl_since_start"), "model_place": m.get("model_place")})
        ko = {"cash": "현금", "lots": "매입 횟수", "stock_cost": "재고 원가", "shelf": "진열 수", "supply": "매입 총액", "networth": "순자산",
              "expired": "폐기", "cust_gain": "손님 할인액", "margin": "이익률", "price_to_list": "정가 대비 판매가", "own_posts": "우리 포럼 글 수",
              "own_dislikes": "우리 글 싫어요", "deals_6h": "최근 6시간 거래", "rev_6h": "최근 6시간 매출", "return_on_supply": "매입 대비 수익률",
              "deals_24h": "24시간 거래", "gross_profit": "판매 이익", "customers": "손님 수", "alive": "영업 중", "grade_c": "C등급 판매"}
        status["board"] = {
            "at": last.get("ts"), "first": next((x["name"] for x in rows if x["rank"] == 1), None),
            "ours": next((x["rank"] for x in rows if x["name"] == cfg["name"]), None), "rows": rows,
            "history": [[s0["ts"], next((x["rank"] for x in s0["shops"] if x["name"] == cfg["name"]), None),
                         next((x["name"] for x in s0["shops"] if x.get("rank") == 1), None)] for s0 in snaps[-200:]],
            "model": {"at": bm.get("at"), "snapshots": bm.get("snapshots"), "pair": bm.get("holdout_pair_accuracy"), "top1": bm.get("holdout_top1"),
                      "weights": [dict(x, ko=ko.get(x["feature"], x["feature"])) for x in (bm.get("weights") or [])[:12]],
                      "score_first": (bm.get("scores") or {}).get(bm.get("first")), "score_ours": (bm.get("scores") or {}).get(cfg["name"]),
                      "lose": [dict(g, ko=ko.get(g.get("feature"), g.get("feature")),
                                    ours=abs(g.get("ours") or 0) if g.get("feature") in NEG_FEATS else g.get("ours"),
                                    first=abs(g.get("first") or 0) if g.get("feature") in NEG_FEATS else g.get("first"))
                               for g in (bm.get("where_we_lose_to_first") or [])[:6]],
                      "win": [dict(g, ko=ko.get(g.get("feature"), g.get("feature"))) for g in (bm.get("where_we_win") or [])[:4]]},
            "plan": BOARD_PLAN,
            "h2h": head_to_head(cfg, next((x["name"] for x in rows if x["rank"] == 1), None))}
    except Exception as e:  # noqa: BLE001
        extra["errors"].append(f"board: {type(e).__name__}: {e}")
    try:                                                                # info desk (user 11-26): contacts, sales, offers sent
        import market_db
        idd = cfg["dir"] / "state" / "infodesk"
        eo = read_json(idd / "early_offer.json", {}) or {}
        status["infodesk"] = {
            "contacts": market_db.jsonl(idd / "contacts.jsonl")[-10:][::-1],
            "sales": market_db.jsonl(idd / "sales.jsonl")[-10:][::-1],
            "outreach": [{k: r.get(k) for k in ("t", "shop", "answer", "error")} for r in market_db.jsonl(cfg["dir"] / "logs" / "outreach.jsonl")[-25:][::-1]],
            "offer": {"shops": len(eo.get("shops") or []), "sent": len(eo.get("sent") or {}), "approved": bool(eo.get("approved"))},
            "launch": read_json(idd / "launch.json", None),
            "threads": infodesk_threads(cfg)}
        # user 11-27: the app shows only the last 24 h of the info desk (messages, sales, offers, link opens)
        day_ago = time.time() - 86400
        idk = status["infodesk"]
        for k in ("contacts", "sales", "outreach"):
            idk[k] = [r for r in idk.get(k) or [] if (r.get("t") or 0) >= day_ago]
        th = []
        for x in idk.get("threads") or []:
            ms = [m for m in x.get("msgs") or [] if (m.get("t") or 0) >= day_ago]
            if ms:
                th.append(dict(x, msgs=ms, owner=any(m["who"] == "owner" for m in ms), opens=sum(m["who"] == "open" for m in ms),
                               hot=sum(1 for m in ms if m.get("tag") in ("구매 의사", "문의", "관심")),
                               status=next((m["tag"] + " (사장님)" for m in reversed(ms) if m.get("tag") and m["who"] == "owner"),
                                           next((m["tag"] for m in reversed(ms) if m.get("tag")), ""))))
        idk["threads"] = th
    except Exception as e:  # noqa: BLE001
        extra["errors"].append(f"infodesk: {type(e).__name__}: {e}")
    sc = read_json(cfg["state_dir"] / "scorecard.json", None)           # the goals in numbers (ops/scorecard.py)
    if sc:
        status["scorecard"] = sc
    try:                                                                # user 11-27: one-glance tiles at the top of the app
        status["summary"] = summary_tiles(cfg, status)
        # 11-28 15:30 owner ("어플과 실제 현금의 금액이 다른거같아"): the cash tile came from the last board snapshot (up to
        # 10 min old) while the headline credits are the wallet read now; show the wallet in both, keep the board figure
        a_ = status.get("agent") or {}
        if a_.get("credits_basis") == "wallet" and isinstance(a_.get("credits"), (int, float)):
            status["summary"]["cash_board"] = status["summary"].get("cash")
            status["summary"]["cash"] = a_["credits"]
    except Exception as e:  # noqa: BLE001
        extra["errors"].append(f"summary: {type(e).__name__}: {e}")
    for key, fname, keys in (("investigation", "investigation.json", ("at", "why", "summary", "cost_usd", "ops")),
                             ("fixer", "fixer.json", ("at", "state", "summary", "files", "commit", "cost_usd"))):
        x = read_json(cfg["state_dir"] / fname, None)                   # investigator and fixer (ops/investigate.py, ops/fixer.py)
        if x:
            status[key] = {k: x.get(k) for k in keys}
    ex = read_json(cfg["state_dir"] / "experiments.json", None)         # A/B tests (ops/experiments.py)
    if ex:
        status["experiments"] = [{k: e.get(k) for k in ("path", "a", "b", "kind", "status", "metrics", "final")}
                                 for e in sorted(ex.values(), key=lambda x: -x.get("started", 0))[:6]]
    gd = read_json(cfg["state_dir"] / "guard.json", None)               # safety lines (ops/guard.py)
    if gd:
        status["guard"] = {"freeze_until": gd.get("freeze_until"), "last_trip": gd.get("last_trip"), "last_trials": (gd.get("last_trials") or [])[:6]}
    rv = read_json(cfg["state_dir"] / "review.json", None)              # the reviewer: were the roles' changes right?
    if rv:
        status["review"] = {k: rv.get(k) for k in ("at", "summary", "params_changed")}
    tl = read_json(cfg["state_dir"] / "tasks.json", None)              # tasks followed until their check passes (ops/tasks.py)
    if tl:
        status["tasks"] = [{k: t.get(k) for k in ("id", "text", "check", "by", "status", "tells", "created", "closed_at")}
                           for t in tl if t.get("status") == "open"] + \
                          [{k: t.get(k) for k in ("id", "text", "check", "by", "status", "tells", "created", "closed_at")}
                           for t in tl if t.get("status") != "open"][-6:]
    aud = read_json(cfg["state_dir"] / "audit.json", None)
    if aud:
        status["audit"] = {k: aud.get(k) for k in ("at", "problem", "report", "check", "last_verdict", "verdict_why", "params_changed",
                                                    "reverted", "share_1h", "shelf")}
    strat = read_json(cfg["state_dir"] / "strategy.json", None)
    if strat:
        status["strategy"] = {k: strat.get(k) for k in ("at", "summary", "targets", "model")}
    return status, extra


def merge_alerts(cfg, status):
    """The alerts watch.py keeps: active ones first, then the latest resolved, at most 20."""
    al = read_json(cfg["state_dir"] / "alerts.json", {})
    active = sorted(((v.get("level", "info"), v.get("text", ""), v.get("first", 0)) for v in (al.get("active") or {}).values()),
                    key=lambda x: ({"crit": 0, "warn": 1}.get(x[0], 2), -x[2]))
    out = [{"level": l, "text": t, "ts": int(ts), "active": True} for l, t, ts in active]
    for r in al.get("recent") or []:
        if len(out) >= 20:
            break
        if not any(o["text"] == r.get("text") for o in out):
            out.append({"level": r.get("level", "info"), "text": r.get("text", ""), "ts": int(r.get("ts", 0)),
                        "active": False})
    status["alerts"] = out
    return status


def save(cfg, status, extra, write=True):
    write_json_atomic(cfg["state_dir"] / "status_state.json", extra["state"])
    if write and (cfg["dir"].is_dir() or cfg.get("out_given")):    # a mistyped --dir gets no new folder
        write_json_atomic(cfg["out"], status)


def refresh(cfg, write=True):
    with state_lock(cfg):
        status, extra = collect(cfg)
        merge_alerts(cfg, status)
        save(cfg, status, extra, write)
    return status, extra


# --- the one-screen summary

def summary(status, extra):
    a, s, l, m = status["agent"], status["stock"], status["llm"], status["market"]
    t, w = status.get("today") or {}, status.get("wallets") or {}
    L = [f"[R4 상태] {status['updated_at'].replace('T', ' ')[:16]} KST · 시장 {m['url']} · "
         + (f"라운드 {m['round']}" if m.get("open") else f"Round 4 디렉터리 카드 없음 ({extra.get('market_error')})")]
    if a.get("credits") is not None:
        rank = f"학생 중 {a['rank']}/{a['rank_of']}위" if a.get("rank") else "순위 계산 불가"
        if a.get("rank_basis") == "all shops":
            rank = f"전체 가게 중 {a['rank']}/{a['rank_of']}위" if a.get("rank") else rank
        if a.get("rank_basis") and not a.get("rank"):
            rank = f"아직 순위 없음 (학생 가게 {a.get('rank_of')}곳)" if a.get("rank_basis") == "students" else "아직 순위 없음"
        L.append(f"{a['name']}: 크레딧 {fmt(a['credits'])} (시작 {fmt(a['credits_start'])}, {a['profit']:+,}) · {rank}"
                 + (" · 지갑 잔액 기준" if a.get("credits_basis") == "wallet"
                    else "" if a.get("credits_basis") in ("credits", "balance") else " · 추정: 시작+profit"))
        if a.get("deals_round") is not None:              # a board that still carries numbers (rehearsal)
            L.append(f"이번 라운드: 판매 {fmt(a.get('deals_round'))}건, 매출 {fmt(a.get('revenue_round'))}, "
                     f"book {fmt(a.get('book'))}, 파산 {a.get('bankruptcies') or 0}회")
    elif not m.get("open"):
        L.append(f"{a['name']}: 시장이 열리지 않아 보드를 읽지 않음 (열리면 크레딧과 순위가 나옴)")
    else:
        L.append(f"{a['name']}: 보드에 아직 없음 (Round 4 가게로 참가 전이거나 보드가 라운드 {m.get('round')})")
    L.append(f"오늘(KST): 판매 {t.get('deals', 0)}건 · 매출 {fmt(t.get('sales'))} · 수수료 {fmt(t.get('fees'))} · "
             f"이익(판매가-수수료-원가) {fmt(t.get('gain'))} · 손님 {a.get('customers_today', 0)}명 "
             f"(손님 {t.get('customer_deals', 0)}건, 에이전트 {t.get('agent_deals', 0)}건)")
    mo = (status.get("metrics") or {}).get("ours") or {}
    L.append(f"       매입 {fmt(t.get('bought'))} · 보관료 {fmt(t.get('storage'))} · 폐기(기한 지남) {fmt(t.get('expired_cost'))} · "
             f"시장 전체 거래 {fmt(t.get('market_deals'))}건")
    if mo:
        wc = (status.get("metrics") or {}).get("wallet_check") or {}
        L.append(f"       24시간: 이익 {fmt(mo.get('gain_24h'))} - 가스비 {fmt(mo.get('gas_24h'))} (송금 {fmt(mo.get('lots_24h'))}번) = "
                 f"{fmt(mo.get('gain_after_gas_24h'))} · 손님 {fmt(mo.get('buyers'))}명 중 다시 온 손님 {fmt(mo.get('repeat_buyers'))}명"
                 + (f" · 지갑 대조 차이 {wc.get('surplus'):+,}" if wc.get("surplus") is not None else ""))
    L.append(f"재고: {fmt(s.get('units'))}개 · {fmt(s.get('skus'))}종 · 원가 {fmt(s.get('value_cost'))}")
    pos, n_cards = a.get("list_position"), extra.get("agents_with_card") or 0
    L.append("손님 목록: " + ("- (시장이 아직 안 열림)" if pos is None and not m.get("open") else
                            "없음 (시장 /api/agents 에 카드가 없음)" if pos is None else
                            f"등록됨 · 카드 있는 에이전트 {n_cards}곳 " +
                            ("(손님에게 모두 보임, 순서는 무작위)" if n_cards <= VISIBLE
                             else f"(손님마다 무작위 {VISIBLE}곳만 봄)"))
             + f" · 카드 {'정상' if a.get('card_ok') else '응답 없음' if a.get('card_ok') is False else '-'}"
             + f" · 가게 {'alive' if a.get('alive') else '죽음' if a.get('alive') is False else '-'}")
    spent = lambda v, c: f"${v:.2f}" + (f" / ${c:g}" if isinstance(c, (int, float)) else "") if isinstance(v, (int, float)) else "-"
    L.append(f"LLM: {l.get('model') or '-'} · 오늘 {spent(l.get('spent_today_usd'), l.get('daily_cap_usd'))} · "
             f"누적 {spent(l.get('spent_total_usd'), l.get('total_cap_usd'))} · 1시간 "
             f"{spent(l.get('spent_hour_usd'), l.get('hourly_cap_usd'))}"
             + (f" · 상태 {l['state']}" if l.get("state") and l.get("state") != "normal" else "")
             + ("" if l.get("proxy_ok") else " · 프록시 안 씀 (리허설 --llm-base)" if l.get("proxy_ok") is None
                else f" · 프록시 응답 없음 ({extra.get('proxy_error')})"))
    tok = lambda v: "-" if v is None else f"{v:,.1f} tOKRW"
    L.append(f"지갑: 가게(shop) {tok(w.get('shop_tokrw'))}"
             + (f" · 구매용(buyer) {tok(w.get('buyer_tokrw'))}" if w.get("buyer_tokrw") else ""))
    for al in status.get("alerts") or []:
        if al.get("active"):
            L.append(f"  [{al['level']}] {al['text']}")
    if extra.get("errors"):
        L.append("읽기 오류: " + "; ".join(extra["errors"])[:300])
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir")
    ap.add_argument("--state-dir", help="default ~/.local/state/r4-ops/<folder>-<hash> (what run.sh uses)")
    ap.add_argument("--market")
    ap.add_argument("--name")
    ap.add_argument("--proxy")
    ap.add_argument("--out")
    ap.add_argument("--start", type=int, help="starting credits (server START_CAPITAL, default 5,000,000)")
    ap.add_argument("--no-write", action="store_true", help="print only; app/status.json is left as it is")
    ap.add_argument("--json", action="store_true", help="print status.json instead of the summary")
    ap.add_argument("--no-ledger", action="store_true")
    ap.add_argument("--no-chain", action="store_true")
    ap.add_argument("--any-round", action="store_true", help="also read a board that is not Round 4")
    a = ap.parse_args()
    cfg = config(a)
    status, extra = refresh(cfg, write=not a.no_write)
    print(json.dumps(status, ensure_ascii=False, indent=1) if a.json else summary(status, extra))


if __name__ == "__main__":
    sys.exit(main())
