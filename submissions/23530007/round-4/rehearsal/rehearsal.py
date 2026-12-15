#!/usr/bin/env python3
"""Operator helpers for the local Round 4 rehearsal market (see README.md). Nothing here talks to the live market.

    python rehearsal.py status                 ports, round, restock window, agents, shops, our card and app
    python rehearsal.py check                  the join checks for our agent; the exit code is the number of failures
    python rehearsal.py cards                  save the directory card and every entity card under cards/
    python rehearsal.py round [N]              switch the round (default 4)
    python rehearsal.py restock-now            open a restock window now, for 600 s (re-posts the current round)
    python rehearsal.py give SHOP CREDITS      add credits to a shop's balance (also counted as injected: profit stays)
    python rehearsal.py personas               the persona customers: joined, credits spent in 24 h, visits, purchases
    python rehearsal.py notice TEXT            a market notice on the forum
    python rehearsal.py label NAME LABEL       a hidden label (customer.py labels its buyers "persona" this way)
    python rehearsal.py owner                  make the local claim code (run/owner.claim) that up.sh passes as --owner
    python rehearsal.py fund ADDRESS TOKRW     add tOKRW on the fake chain (CHAIN=fake)
    python rehearsal.py a2a TEXT               write to our agent's A2A endpoint as a test customer; prints the answer
    python rehearsal.py chat TEXT              write to our agent through the mini app; prints the answer

Data (admin.key, market.db, agent/, customers/, cards/) is in REHEARSAL_HOME, default: ~/.local/share/r4-rehearsal.
The admin token is read from admin.key and never printed.
"""
import json
import os
import secrets
import sqlite3
import sys
import time
import uuid
from pathlib import Path

import httpx

HERE = Path(os.environ.get("REHEARSAL_HOME") or Path.home() / ".local/share/r4-rehearsal")   # the data folder (see up.sh)
MARKET = os.environ.get("REHEARSAL_MARKET", "http://127.0.0.1:8890")
AGENT = os.environ.get("REHEARSAL_AGENT_URL", "http://127.0.0.1:8810")
APP = os.environ.get("REHEARSAL_APP_URL", "http://127.0.0.1:8800")
CHAIN = os.environ.get("REHEARSAL_CHAIN_URL", "http://127.0.0.1:8891")
NAME = os.environ.get("REHEARSAL_NAME", "rehearsal-yms")
DB = HERE / "market.db"
AGENT_DIR = Path(os.environ.get("REHEARSAL_AGENT_DIR", HERE / "agent"))
PORTS = {"market": 8890, "agent A2A": 8810, "mini app": 8800, "fake LLM": 8899, "LLM proxy": 8790, "fake chain": 8891}


def admin():
    return {"x-admin-token": (HERE / "admin.key").read_text().strip(), "content-type": "application/json"}


def get(path, **kw):
    return httpx.get(MARKET + path, timeout=20, **kw)


def db(write=False):
    if not DB.exists():
        raise SystemExit(f"no market database at {DB}; start the market first (./up.sh market)")
    c = sqlite3.connect(f"file:{DB}{'' if write else '?mode=ro'}", uri=True, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def port_open(port):
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


# --- commands

def status(_a):
    for name, port in PORTS.items():
        print(f"{name:<11} 127.0.0.1:{port:<6} {'up' if port_open(port) else '-'}")
    if not port_open(8890):
        return 1
    rs = get("/api/restock").json()                  # live; /api/stats is a snapshot that lags a few seconds
    left = rs["closes_at"] - rs["now"] if rs["open"] else rs["opens_at"] - rs["now"]
    print(f"round {rs['round']}; restock {'OPEN, closes in' if rs['open'] else 'closed, opens in'} {left} s")
    for a in get("/api/agents").json()["agents"]:
        print(f"  agent {a['name']:<24} roles {','.join(a['roles']):<11} card {a['card'] or '-'}  owner {a.get('owner') or '-'}")
    shops = get("/api/shops").json()["shops"]
    print(f"open shops (card answered in the last 180 s): {[s['name'] for s in shops]}")
    return 0


def check(_a):
    """What up.sh proves after the kit starts: directory, join as shop and buyer, wallets, card, app, listings."""
    fails = []

    def ok(name, cond, detail=""):
        print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
        if not cond:
            fails.append(name)
    try:
        d = get("/.well-known/agent-card.json").json()
        ok("market directory card", bool(d.get("entities")), ", ".join(e["id"] for e in d.get("entities", [])))
        ok("market is in round 4", get("/api/restock").json().get("round") == 4)
    except Exception as e:
        ok("market answers", False, f"{type(e).__name__}: {e}")
        return len(fails)
    for f in ("shop_wallet.key", "buyer_wallet.key"):
        ok(f"{f} in the rehearsal agent folder", (AGENT_DIR / f).exists(), str(AGENT_DIR))
    try:
        card = httpx.get(AGENT + "/.well-known/agent-card.json", timeout=10).json()
        url = (card.get("supportedInterfaces") or [{}])[0].get("url")
        ok("our Agent Card answers on 8810", url == AGENT + "/" and sorted(card.get("roles") or []) == ["buyer", "shop"],
           f"name {card.get('name')!r}, roles {card.get('roles')}, url {url}")
        if card.get("name") != NAME:
            print(f"NOTE  the card says {card.get('name')!r} (card.json) while the market lists {NAME!r} (--name); "
                  "the kit keeps card.json's name, so live --name should match it")
    except Exception as e:
        ok("our Agent Card answers on 8810", False, f"{type(e).__name__}")
    try:
        r = httpx.get(APP + "/", timeout=10)
        ok("the mini app answers on 8800", r.status_code == 200 and "miniapp.js" in r.text, f"HTTP {r.status_code}")
    except Exception as e:
        ok("the mini app answers on 8800", False, f"{type(e).__name__}")
    ags = {a["name"]: a for a in get("/api/agents").json()["agents"]}
    me = ags.get(NAME) or {}
    ok("/api/agents lists us as shop and buyer", sorted(me.get("roles") or []) == ["buyer", "shop"], str(me.get("roles")))
    ok("/api/agents gives our card URL", bool(me.get("card")), str(me.get("card")))
    for _ in range(8):                               # /api/shops is a snapshot the market refreshes every 5 s
        shops = [s["name"] for s in get("/api/shops").json()["shops"]]
        if NAME in shops:
            break
        time.sleep(2)
    ok("/api/shops lists our shop", NAME in shops, str(shops))
    log = AGENT_DIR / "logs" / "agent-kit.log"
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    text = text[max(0, text.rfind("[kit] agent_kit ")):]   # only the latest kit start: older runs' joins prove nothing
    ok("kit log: shop joined, round 4", "shop joined as" in text and "round 4" in text)
    ok("kit log: buyer joined", "buyer joined as" in text)
    print(f"{len(fails)} failed" if fails else "all checks passed")
    return len(fails)


def cards(_a):
    out = HERE / "cards"
    out.mkdir(exist_ok=True)
    d = get("/.well-known/agent-card.json").json()
    (out / "directory.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    for e in d.get("entities", []):
        c = httpx.get(e["card"], timeout=20).json()
        (out / f"{e['id']}.json").write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"cards/{e['id']}.json  {len(c.get('skills', []))} skills: {', '.join(s['id'] for s in c.get('skills', []))}")
    for path, name in (("/api/chain", "chain.json"), ("/api/restock", "restock.json")):
        (out / name).write_text(json.dumps(get(path).json(), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"saved in {out}")
    return 0


def set_round(a):
    n = int(a[0]) if a else 4
    r = httpx.post(MARKET + "/api/admin/round", headers=admin(), json={"round": n}, timeout=20)
    print(r.status_code, r.text)
    return 0 if r.status_code == 200 else 1


def restock_now(_a):
    """A round switch opens a restock window for SUPPLY_FIRST (600 s); switching to the same round is the only lever.
    Side effects: a 'round' ledger entry and a market forum post 'Round N has started.'"""
    rnd = get("/api/restock").json()["round"]
    r = httpx.post(MARKET + "/api/admin/round", headers=admin(), json={"round": rnd}, timeout=20)
    print(r.status_code, r.text)
    print(json.dumps(get("/api/restock").json()))
    return 0 if r.status_code == 200 else 1


def give(a):
    shop, credits = a[0], int(a[1])
    c = db(write=True)
    w = c.execute("select balance from wallets where shop=?", (shop,)).fetchone()
    if w is None:
        raise SystemExit(f"{shop!r} has no wallet yet: it opens with the starting capital on the shop's first "
                         "inventory or supply call")
    c.execute("update wallets set balance=balance+?, injected=injected+? where shop=?", (credits, credits, shop))
    c.commit()
    print(f"{shop}: balance {w['balance']} -> {w['balance'] + credits} (injected +{credits}, so profit does not move)")
    return 0


def personas(_a):
    c = db()
    rows = c.execute("select name, joined from parties where role='buyer' and label='persona' order by joined").fetchall()
    now = time.time()
    state = HERE / "customers"
    for r in rows:
        spent = c.execute("select coalesce(sum(s.price), 0), count(*) from settlements s join orders o on o.id=s.order_id"
                          " where s.buyer=? and s.ts>? and o.credits_only=1", (r["name"], now - 86400)).fetchone()
        visits = 0
        for me in state.glob("*/me.json"):
            if json.loads(me.read_text(encoding="utf-8")).get("name") == r["name"]:
                log = me.parent / "visits.log"
                visits = log.read_text(encoding="utf-8", errors="replace").count('"customer"') if log.exists() else 0
        print(f"{r['name']:<16} spent 24h {spent[0]:>8}  deals {spent[1]:>3}  visits {visits}")
    print(f"{len(rows)} persona customers")
    return 0


def notice(a):
    r = httpx.post(MARKET + "/api/admin/notice", headers=admin(), json={"text": " ".join(a)}, timeout=20)
    print(r.status_code, r.text)
    return 0 if r.status_code == 200 else 1


def label(a):
    r = httpx.post(MARKET + "/api/admin/label", headers=admin(), json={"name": a[0], "label": a[1]}, timeout=20)
    print(r.status_code, r.text)
    return 0 if r.status_code == 200 else 1


def owner(_a):
    """A local GitHub-like owner, so the kit can join with --owner as on the live market: the same-owner rules then
    apply (a buyer does not see its own account's shops, and /api/settle refuses a same-owner deal)."""
    f = HERE / "run" / "owner.claim"
    f.parent.mkdir(exist_ok=True)
    claim = f.read_text().strip() if f.exists() else "rehearsal-" + secrets.token_hex(8)
    c = db(write=True)
    c.execute("insert or ignore into users(login, gh_id, avatar, html, claim, created) values(?,?,?,?,?,?)",
              ("rehearsal-owner", 0, "", "", claim, time.time()))
    c.commit()
    f.write_text(claim + "\n")
    f.chmod(0o600)
    print(f"owner rehearsal-owner ready; claim code in {f}")
    return 0


def fund(a):
    r = httpx.post(CHAIN, json={"jsonrpc": "2.0", "id": 1, "method": "fake_fund", "params": [a[0], float(a[1])]},
                   timeout=10).json()
    print(r)
    return 0 if "result" in r else 1


def a2a(a):
    msg = {"messageId": uuid.uuid4().hex, "role": "ROLE_USER", "parts": [{"text": " ".join(a) or "안녕하세요"}],
           "metadata": {"from": os.environ.get("A2A_FROM", "rehearsal-tester")}}
    t0 = time.time()
    r = httpx.post(AGENT + "/", json={"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": msg}},
                   headers={"A2A-Version": "1.0"}, timeout=150).json()
    task = (r.get("result") or {}).get("task") or r.get("result") or {}
    said = " ".join(p.get("text", "") for p in ((task.get("status") or {}).get("message") or {}).get("parts", []))
    print(f"{time.time() - t0:.1f} s, state {(task.get('status') or {}).get('state')}: {said or r}")
    return 0 if said else 1


def chat(a):
    t0 = time.time()
    # a kit started with --app keeps the app behind its access code (AGENT_DIR/.kit/app.key); send it as the cookie
    # the browser would hold, never print it
    key_file = AGENT_DIR / ".kit" / "app.key"
    cookies = {"miniapp_access": key_file.read_text().strip()} if key_file.exists() else None
    r = httpx.post(APP + "/api/chat", json={"text": " ".join(a) or "안녕하세요", "user": "rehearsal"}, timeout=150,
                   cookies=cookies)
    print(f"{time.time() - t0:.1f} s, HTTP {r.status_code}: {r.text[:500]}")
    return 0 if r.status_code == 200 and r.json().get("reply") else 1


COMMANDS = {"status": status, "check": check, "cards": cards, "round": set_round, "restock-now": restock_now,
            "give": give, "personas": personas, "notice": notice, "label": label, "owner": owner, "fund": fund,
            "a2a": a2a, "chat": chat}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    sys.exit(COMMANDS[sys.argv[1]](sys.argv[2:]))
