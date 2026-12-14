#!/usr/bin/env python3
"""gen3 C1-C3 (GEN3.md 6.6 C, 8절): the shop's numbers from one tested script. It only reads.

  python metrics.py --shop DIR                  the 8절 table: per KST day and the last 24 hours, plus C2 and C3
  python metrics.py --shop DIR --digest         C3 as a short paragraph for the 21:00 digest (facts, no advice)
  python metrics.py --shop DIR --alert          C2 one line when a threshold is crossed, else nothing (owner only)
  python metrics.py --shop DIR --json           everything as JSON
  python metrics.py --shop DIR --check          the replays in research/gen3-metrics.md (false_zero 28, dashboard)
  python metrics.py --shop DIR --sample 50      C3: a seeded sample of what the intent rule calls intent, to label

Where each number comes from (nothing is estimated from a partial read):
  settles, expiries   the market's whole ledger, paged from seq 0 by 500 (GET /api/ledger?after=), kept only for
                      this shop (data.shop is any URL this shop ever joined with, or its name). With --cache the pages
                      are kept and only new rows are read. If the market cannot be read: logs/ledger.jsonl (the
                      watch's copy) and the output says so. Never "the last 500 rows" (false_zero_settlements 28).
  new tools           logs/forge.jsonl: rows (forge attempts, the dashboard's 도구 제작) and tools whose first
                      passing forge is that day (새 도구).
  search : forge      logs/react.jsonl: read_tool with a name starting "tools:" against forge_tool.
  goal                agent.json goal length now; revisions = commits in the last 7 days that changed the goal text.
  nudges              logs/nudges.jsonl rows (0 while nudges are paused).
  uptime (가동)       an hour of the window is sellable when the kit was up (a react/calls/talk line within 30 min),
                      the ledger shows a live unit, and the shop was not in a stated checkout pause (a reply saying
                      checkouts are stopped, until the next checkout goes out). Each part is shown on its own.
  C2                  "결제서 0장 N시간": hours since the last checkout signed or sent (any source below).
                      "홀딩 최장 N시간": the oldest live hold in .kit/holds.json (gen3 kit) or checkout_locks.json.
  C3                  purchase-intent messages in logs/talk.jsonl (a plain word rule, INTENT below) and how many of
                      their answers carried a checkout_jwt. Gen3: the talk row's "checkout" field, when the kit
                      writes it (see research/gen3-metrics.md). Gen2 logs have no such field, so: the mind's reply in
                      react.jsonl with data.checkout_jwt; auto_checkout.jsonl; else the reply's own words saying it
                      sends a checkout (the same pattern failure-lab used for no_checkout_in_text).

  restock windows     (owner 12/02, for the A6 switch) logs/react.jsonl: every "supply is closed" 429 that named the next
                      window (opens_at, closes_at). Per window: supplied (a ledger supply row in it), tried (a buy
                      call in it that was not a dry quote), quote only, or missed; a missed window is "asleep" when
                      react.jsonl has no step at all inside it (A6's fact line cannot help then).
  model               (owner 12/02, research/decision-model.md 5) .kit/calls.jsonl: each call's [ts, ts+secs] split over
                      KST clock hours. busy % = model seconds / window; hourly p90 = the 90th percentile of busy % over
                      the hours that had a call; desk p50 = median secs. busy replies = talk rows whose reply is the kit's
                      "busy" text (BUSY_REPLY). The report's last line says whether a reopen condition is met:
                      hourly p90 > 80 %, busy replies > 1 % of a day's messages, desk p50 > 15 s two days in a row.
  personas            (owner 12/02) data/personas.sqlite is opened only through a forged tool (read_tool cannot open
                      it). Counted: calls of tools whose logic.py (any version, tools/ and tools/.deprecated/, or the
                      forge_tool args) contains "personas.sqlite", and steps whose args name the file; forge test
                      runs of those tools are shown apart.

Secrets: it reads no key file and prints no token. The ledger is public.
"""
# gen3: new file (GEN3.md 6.6 C1-C3). Not part of the kit's run; forge_runner.py and the hash check are untouched.
import argparse
import base64
import bisect
import datetime as dt
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

KST = dt.timezone(dt.timedelta(hours=9))
MARKET = "https://market.ourolabs.ai"
PAGE = 500
UP_GAP = 1800                  # no line in react/calls/talk for this long: the kit was down
ALERT_NO_CHECKOUT_H = 3        # C2 alert: no checkout this many hours while units are live
ALERT_HOLD_H = 2               # C2 alert: a hold older than this (the gen3 kit releases at 1 hour)
BUSY_REPLY = ("잠시 바빠서 답을 못 했어요", "확인하는 데 조금 더 걸리고 있어요")   # the kit's answer when the mind misses A2A_WAIT (80 s); 12/09 new wording
REOPEN_BUSY_P90 = 80          # decision-model.md 5: reopen when a day's hourly model-busy p90 passes this (%)
REOPEN_BUSY_REPLY = 1         # ... or busy replies pass this % of a day's messages
REOPEN_DESK_P50 = 15          # ... or the desk's median call passes this many seconds two days in a row

# restock windows: a buy call is a step whose action names buying (not a read-only look at the window or the catalog),
# or a POST to /api/supply through market_call. Gen3 tools get their own names, so this is a name rule; see the doc.
BUY_ACTION = re.compile(r"buy|supply|wholesale|purchase|restock_order", re.I)
LOOK_ONLY = re.compile(r"read|view|find|candidate|snapshot|price|quote|check|diag|audit|search|lookup|list", re.I)
WINDOW_429 = re.compile(r'opens_at\\?"?:\s*(\d+)\D{1,12}closes_at\\?"?:\s*(\d+)')
# thisjonghoon 12/12: the mind now learns the window from /api/inventory's "restock" field before any 429
WINDOW_SEEN = re.compile(r'restock\\*"?:\s*\{\\*"open\\*"?:\s*(?:true|false),\s*\\*"opens_at\\*"?:\s*(\d+)\D{1,12}closes_at\\*"?:\s*(\d+)')
SKU_NAME = re.compile(r'\\*"sku\\*":\s*\\*"(G[0-9a-fA-F]{8})\\*",\s*\\*"name\\*":\s*\\*"(.+?)\\*"')
PERSONAS = re.compile(r"personas\.sqlite")
ACTION = re.compile(r'"action": "([^"]+)"')

# C3: purchase intent, a plain word rule: the message asks for a checkout or says it will buy, and does not say to
# hold the checkout back. Hand-checked on two samples of 50 (research/gen3-metrics.md).
INTENT = re.compile(r"결제서|checkout|서명 결제|살게|살 테니|사러 왔|구매하겠|구입하겠|로 하겠|주문하", re.I)
NOT_NOW = re.compile(r"(?:결제서|checkout)[^.?]{0,20}(?:보내지 ?마|보내지 말|사용하지 말|사용하지 않)|"
                     r"확인 (?:전에는|전) 결제서|이번[^.?]{0,10}(?:사지|구매하지|안 사|안 살)", re.I)
# "X가 아니면 구매하지 않겠습니다" is a condition on a purchase, so it stays intent; "이번엔 사지 않을게요" is a no.


def wants_checkout(text):
    text = str(text or "")
    return bool(INTENT.search(text)) and not NOT_NOW.search(text)


# 12/14 morning read, env 1 (owner "고쳐주게"): many intent asks are for goods the shop does not have (phones, fruit,
# toothpaste), where no checkout is possible. A reply that names a price, a G-sku, a count in stock or "재고가 있" is
# taken as "the shop had something to sell for this ask"; C3 is also shown over those asks only. A word rule: a reply
# that says the asked item is missing but offers another stocked one counts as stocked.
STOCK_YES = re.compile(r"\d[\d,]{2,}\s*(?:원|크레딧|credits)|G[0-9a-fA-F]{8}\b|"
                       r"\d+\s*(?:켤레|개|팩|세트|묶음|봉|병|캔)\s*(?:있|이고|이며|남아)|재고(?:가|에|로|는)? ?(?:있|남아)")


# the reply says it sends a checkout (failure-lab/extract.py checkout_text, the no_checkout_in_text pattern)
SENT_WORDS = re.compile(r"결제서를 (?:함께 |바로 |지금 )?(?:보냅니다|보내요|보내드려요|보내드립니다|드립니다|첨부했습니다)|"
                        r"서명된 결제서(?:입니다|를 보냅니다)|서명 결제서를 보냅니다|결제서 ID는 co-")
# the reply says checkouts are stopped (gen2's self-pause; gen3 has no such rule, so this should stay at 0)
PAUSE_WORDS = re.compile(r"결제서 (?:발급|발행)(?:을|은)? ?(?:잠시 |일시 |점검을 위해 )?(?:중지|멈)")


# ---------- reading ----------

def jsonl(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict):
                    r["_line"] = n
                    out.append(r)
    except OSError:
        pass
    return out


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def get_page(base, after, tries=12):
    err = None
    for a in range(tries):
        try:
            req = urllib.request.Request(f"{base.rstrip('/')}/api/ledger?after={after}",
                                         headers={"user-agent": "gen3-metrics"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:                          # the market drops long pages now and then: try again
            err = e
            time.sleep(min(3 + 3 * a, 20))
    raise RuntimeError(f"ledger page after={after}: {err}")


def ledger_cache_path(root):
    """gen3 #70: the one ledger cache every reader of metrics.py should pass (hermes, consolidate, app_gen3)."""
    return str(Path(root) / ".kit" / "metrics-ledger.jsonl")


def market_ledger(base, cache=None):
    """Every ledger row from seq 1, paged by 500. With a cache file, only rows after its last seq are read.
    gen3 #70: several processes may share one cache, so the read-page-append runs under an exclusive lock on
    <cache>.lock, and rows are kept once per seq (a row written twice by an older reader is read once)."""
    lock = None
    if cache:
        import fcntl
        lock = open(str(cache) + ".lock", "a")
        fcntl.flock(lock, fcntl.LOCK_EX)             # the other reader finishes its append first; then we see its rows
    try:
        seen, rows = set(), []
        for r in (jsonl(cache) if cache else []):
            r.pop("_line", None)
            if isinstance(r.get("seq"), int) and r["seq"] not in seen:
                seen.add(r["seq"])
                rows.append(r)
        rows.sort(key=lambda r: r["seq"])
        seq = rows[-1]["seq"] if rows else 0
        new = []
        while True:
            page = get_page(base, seq)
            new += [r for r in page if r.get("seq") not in seen]
            if len(page) < PAGE:
                break
            seq = page[-1]["seq"]
        if cache and new:
            with open(cache, "a", encoding="utf-8") as f:
                for r in new:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return rows + new
    finally:
        if lock:
            lock.close()                                # closing releases the flock


def shop_rows(rows, name, extra_urls=()):
    """This shop's ledger rows: joins under its name, and rows whose data.shop is its name or any URL it joined with."""
    urls = {r["data"].get("url") for r in rows if r.get("kind") == "join" and (r.get("data") or {}).get("name") == name}
    urls |= set(extra_urls)
    urls.discard(None)
    keys = urls | {name}
    return [r for r in rows if (r.get("data") or {}).get("shop") in keys or (r.get("data") or {}).get("name") == name]


def shop_name(shop, given):
    if given:
        return given
    for r in jsonl(shop / "logs" / "ledger.jsonl"):
        if r.get("kind") == "join" and (r.get("data") or {}).get("name"):
            return r["data"]["name"]
    raise SystemExit("shop name unknown: pass --name")


def sleep_secs(line):
    """How long a react.jsonl sleep line put the mind to sleep, clamped as agent_kit.py does (30..3600 s, else 300)."""
    try:
        v = str((json.loads(line).get("args") or {}).get("seconds", ""))
    except (ValueError, AttributeError):
        return 300
    return max(30, min(int(v) if v.isdigit() else 300, 3600))


def asleep_marks(asleep):
    """Alive marks every UP_GAP/2 s across each sleep (thisjonghoon 12/12 morning read: 22:01-23:01 on 12/11 was a
    3,600 s sleep, not a kit outage, yet it counted as down). A crash during a sleep still reads as up until the
    sleep would have ended; at most an hour."""
    out = []
    for ts, secs in asleep:
        out += [ts + k for k in range(UP_GAP // 2, int(secs), UP_GAP // 2)] + [ts + secs]
    return out


def react_scan(path):
    """The react.jsonl facts metrics needs. Lines are parsed only when they can matter (the file is 40 MB)."""
    out = {"acts": [], "mind_replies": [], "signed": [], "steps": [], "announce": [], "persona_args": [],
           "forged_logic": {}, "asleep": [], "seen": [], "names": {}}
    try:
        f = open(path, encoding="utf-8")
    except OSError:
        return out
    with f:
        for n, line in enumerate(f, 1):
            m = ACTION.search(line[:4000]) or ACTION.search(line)
            action = m.group(1) if m else None
            if '"sku' in line and '"name' in line:          # thisjonghoon 12/12: sku -> product name, for the checkout match
                for k, v in SKU_NAME.findall(line):
                    out["names"].setdefault(k, v)
            if "opens_at" in line and "restock" in line:     # thisjonghoon 12/12: windows read off /api/inventory
                i = line.rfind('"ts": ')
                try:
                    t0 = float(line[i + 6:].split(",")[0].split("}")[0]) if i >= 0 else None
                except ValueError:
                    t0 = None
                if t0 is not None:
                    out["seen"] += [(t0, int(o), int(c)) for o, c in WINDOW_SEEN.findall(line)]
            buyish = bool(action and BUY_ACTION.search(action) and not LOOK_ONLY.search(action)) or (
                action == "market_call" and "/api/supply" in line)
            need = (action in ("forge_tool", "reply") or (action == "read_tool" and '"tools:' in line)
                    or buyish or "supply is closed" in line or "personas.sqlite" in line
                    or ('"checkout_jwt"' in line and '"ok": true' in line))
            if not need:
                i = line.rfind('"ts": ')
                if i >= 0:
                    try:
                        ts = float(line[i + 6:].split(",")[0].split("}")[0])
                        out["acts"].append(("act", ts))
                        out["steps"].append((ts, action, False, False))
                        if action == "sleep":   # thisjonghoon 12/12: the kit is up while the mind sleeps
                            out["asleep"].append((ts, sleep_secs(line)))
                    except ValueError:
                        pass
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            ts = r.get("ts")
            if not isinstance(ts, (int, float)):
                continue
            action, args = r.get("action"), r.get("args") if isinstance(r.get("args"), dict) else {}
            obs = str(r.get("observation") or "")
            if action == "forge_tool":
                out["acts"].append(("forge", ts))
                if PERSONAS.search(str(args.get("logic") or "")):
                    out["forged_logic"].setdefault(str(args.get("name")), ts)
            elif action == "read_tool" and str(args.get("name", "")).startswith("tools:"):
                out["acts"].append(("search", ts))
            elif action == "reply":
                d = args.get("data")
                jwt = isinstance(d, dict) and bool(d.get("checkout_jwt"))
                out["mind_replies"].append((ts, str(args.get("text") or "").strip(), jwt,
                                            jwt_sku(d.get("checkout_jwt")) if jwt else None))
                if jwt:
                    out["signed"].append(ts)
            if obs.startswith('{"ok": true') and '"checkout_jwt"' in obs[:200] and action != "reply":
                out["signed"].append(ts)                # a tool the mind called returned a signed checkout
            if "supply is closed" in obs and (w := WINDOW_429.search(obs)):   # owner 12/02: the window a 429 named
                out["announce"].append((ts, int(w.group(1)), int(w.group(2)), action, n, args.get("dry") is True))
            if action != "forge_tool" and PERSONAS.search(json.dumps(args, ensure_ascii=False)):
                out["persona_args"].append((ts, action, n))
            dry = args.get("dry") is True
            post = str(args.get("method", "")).upper() == "POST" and "/api/supply" in str(args.get("path", "")) \
                and "price" not in str(args.get("path", ""))
            attempt = (buyish and action != "market_call" and not dry) or (action == "market_call" and post and not dry)
            out["acts"].append(("act", ts))
            out["steps"].append((ts, action, attempt, dry and (buyish or post)))
    out["steps"].sort()
    return out


def persona_tools(root, forged):
    """{tool: first time seen} for tools whose logic.py, in any version, names personas.sqlite."""
    found = dict(forged)
    for base in (root / "tools", root / "tools" / ".deprecated"):
        for logic in base.glob("*/logic.py"):
            try:
                if PERSONAS.search(logic.read_text(encoding="utf-8", errors="replace")):
                    found.setdefault(logic.parent.name.split("@")[0], None)
            except OSError:
                pass
    return found


def kday(ts):
    return dt.datetime.fromtimestamp(ts, KST).strftime("%m/%d")


def kclock(ts):
    return dt.datetime.fromtimestamp(ts, KST).strftime("%m/%d %H:%M")


# ---------- C3: which answers carried a checkout ----------

# thisjonghoon 12/07 (morning read, approved): a checkout for another item than the one asked for counted as delivered
# (12/06 11:30 Kenya AA asked, crackers signed). A checkout "matches" when a word of the signed item's name, minus
# generic words, is in the customer's message (or a word of the message is in the name). None: the item name could
# not be read from the reply (mind replies in free words).
MATCH_GENERIC = set("소비기한 유통기한 국산 국내산 상등급 등급 정품 상품 제품 신상 특가 할인 무료 배송 실제 재고 가격 "
                    "확인 부탁 결제서 결제 서명 구매 문의 안녕하세요 있나요 찾습니다 찾고 그리고 아니라".split())
CHECKOUT_NAME = re.compile(r"^(.+?)\s+[\d,]+원입니다")


def _words(text):
    out = set()
    for w in re.findall(r"[가-힣A-Za-z0-9]+", str(text or "").lower()):
        w = re.sub(r"\d+", "", w)                      # 228g, 2팩, 소비기한2027 -> g, 팩, 소비기한
        w = re.sub(r"^(?:kg|g|ml|l|t|개입|개|팩|봉|롤|구|병|세트|입|x)$", "", w)
        if len(w) >= 2 and w not in MATCH_GENERIC:
            out.add(w)
    return out


def jwt_sku(tok):
    """thisjonghoon 12/12: the SKU inside a checkout JWT's payload (cert.cert.sku), or None."""
    try:
        part = str(tok).split(".")[1]
        cert = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)).decode())
        while isinstance(cert, dict) and "sku" not in cert and isinstance(cert.get("cert"), dict):
            cert = cert["cert"]
        return cert.get("sku") if isinstance(cert, dict) else None
    except (IndexError, ValueError, UnicodeDecodeError, AttributeError):
        return None


def checkout_match(text, reply, sku=None, sku_name=None):
    """True / False / None (item name not readable). thisjonghoon 12/12: when the reply has no "<name> N원입니다"
    line, the name comes from the checkout JWT's SKU (and the SKU itself counts if the customer wrote it)."""
    m = CHECKOUT_NAME.search(str(reply or "").strip())
    ask = re.sub(r"[^가-힣a-z0-9]", "", str(text or "").lower())
    if sku and sku.lower() in ask:
        return True
    raw = m.group(1) if m else sku_name
    if not raw:
        return None
    name = re.sub(r"[^가-힣a-z0-9]", "", raw.lower())
    nw, aw = _words(raw), _words(text)
    return any(w in ask for w in nw) or any(w in name for w in aw if len(w) >= 3)


def classify_talk(talk, mind_replies, auto, names=None):
    """Each talk row gets intent (bool) and checkout (True/False) with the source that decided it."""
    by_text = defaultdict(list)
    for ts, text, jwt, *rest in mind_replies:
        by_text[text].append((ts, jwt, rest[0] if rest else None))
    auto_replies = {str(a.get("reply") or "").strip() for a in auto if a.get("checkout_jwt")}
    out = []
    for t in talk:
        reply = str(t.get("reply") or "").strip()
        row = {"ts": t.get("ts"), "line": t["_line"], "from": t.get("from"), "by": t.get("by"),
               "intent": wants_checkout(t.get("text")), "pause": bool(PAUSE_WORDS.search(reply)),
               "stocked": bool(STOCK_YES.search(reply))}
        if isinstance(t.get("checkout"), bool):         # gen3 kit field: exact
            row["checkout"], row["source"] = t["checkout"], "talk.checkout"
        elif t.get("by") == "mind" and any(abs(ts - t["ts"]) < 900 for ts, *_ in by_text.get(reply, [])):
            jwt = any(j for ts, j, _ in by_text[reply] if abs(ts - t["ts"]) < 900)
            row["checkout"], row["source"] = jwt, "react.reply.data"
        elif reply in auto_replies:
            row["checkout"], row["source"] = True, "auto_checkout"
        else:
            row["checkout"], row["source"] = bool(SENT_WORDS.search(reply)), "reply words"
        sku = next((k for ts, j, k in by_text.get(reply, []) if j and k and abs(ts - t.get("ts", 0)) < 900), None)
        row["match"] = checkout_match(t.get("text"), reply, sku, (names or {}).get(sku)) if row["checkout"] else None
        out.append(row)
    return out


# ---------- the numbers ----------

class Shop:
    def __init__(self, root, name=None, market=MARKET, cache=None, offline=False, now=None, archive=None):
        self.root = Path(root)
        # gen3 #70 (Fable check, CUTOVER step 3): gen2's failure-lab/ and auto_checkout.jsonl leave the shop for
        # an archive outside the shop; --archive points there. checkout_locks.json is not read from the
        # archive: it is gen2's lock state and must not show up as a gen3 hold.
        self.archive = Path(archive) if archive else None
        self.now = now or time.time()
        self.name = shop_name(self.root, name)
        self.local = jsonl(self.root / "logs" / "ledger.jsonl")
        card_url = (read_json(self.root / "card.json", {}) or {}).get("url")
        self.ledger_note = None
        self.all_rows = None
        if offline:
            self.ledger, self.ledger_source = self.local, "logs/ledger.jsonl (offline)"
        else:
            try:
                self.all_rows = market_ledger(market, cache)
                self.ledger = shop_rows(self.all_rows, self.name, [card_url] if card_url else [])
                self.ledger_source = f"market /api/ledger, {len(self.all_rows)} rows from seq 1"
                lost = {r["seq"] for r in self.ledger} - {r["seq"] for r in self.local}
                if lost:
                    self.ledger_note = f"logs/ledger.jsonl is missing {len(lost)} of this shop's rows"
            except RuntimeError as e:
                self.ledger, self.ledger_source = self.local, f"logs/ledger.jsonl (market unread: {e})"
        self.ledger = sorted((r for r in self.ledger if r.get("ts", 0) <= self.now), key=lambda r: r["seq"])
        self.talk = [t for t in jsonl(self.root / "logs" / "talk.jsonl") if t.get("ts", 0) <= self.now]
        self.forge = [r for r in jsonl(self.root / "logs" / "forge.jsonl") if r.get("ts", 0) <= self.now]
        self.nudges = [r for r in jsonl(self.root / "logs" / "nudges.jsonl") if r.get("ts", 0) <= self.now]
        self.auto = jsonl(self.gen2_file("auto_checkout.jsonl"))
        rs = react_scan(self.root / "logs" / "react.jsonl")
        acts, mind_replies, signed = rs["acts"], rs["mind_replies"], rs["signed"]
        self.acts = [(k, ts) for k, ts in acts if ts <= self.now]
        self.steps = [x for x in rs["steps"] if x[0] <= self.now]
        self.step_ts = [x[0] for x in self.steps]
        self.announce = [x for x in rs["announce"] if x[0] <= self.now]
        self.persona_args = [x for x in rs["persona_args"] if x[0] <= self.now]
        self.persona_tools = persona_tools(self.root, rs["forged_logic"])
        self.talk_rows = classify_talk(self.talk, mind_replies, self.auto, rs.get("names"))
        self.seen = [x for x in rs.get("seen") or [] if x[0] <= self.now]
        self.calls = sorted((r["ts"], float(r.get("secs") or 0)) for r in jsonl(self.root / ".kit" / "calls.jsonl")
                            if isinstance(r.get("ts"), (int, float)) and r["ts"] <= self.now)
        # thisjonghoon 12/10 front.decide (research/decision-attach-20261210.md): one row per decision call
        self.decisions = [r for r in jsonl(self.root / ".kit" / "decisions.jsonl")
                          if isinstance(r.get("ts"), (int, float)) and r["ts"] <= self.now]
        self.alive = sorted(x for x in [ts for _, ts in self.acts] + [t["ts"] for t in self.talk] + [c[0] for c in self.calls]
                            + asleep_marks(rs.get("asleep") or [])
                            if isinstance(x, (int, float)) and x <= self.now)
        self.signed = sorted(s for s in signed + [a["ts"] for a in self.auto if isinstance(a.get("ts"), (int, float))]
                             if s <= self.now)

    def gen2_file(self, rel):
        """A gen2 file: in the shop before the cutover, in the archive after it."""
        here = self.root / rel
        if here.exists() or not self.archive:
            return here
        return self.archive / rel

    # --- ledger facts ---
    def kind(self, k, a=0, b=None):
        b = self.now if b is None else b
        return [r for r in self.ledger if r["kind"] == k and a <= r["ts"] < b]

    def live_units(self):
        """[(unit, supplied_ts, gone_ts or None)] from supply, settle and expire rows."""
        start, end = {}, {}
        for r in self.ledger:
            d = r["data"]
            if r["kind"] == "supply":
                for u in d.get("units") or []:
                    start.setdefault(u, r["ts"])
            elif r["kind"] == "settle" and d.get("unit"):
                end.setdefault(d["unit"], r["ts"])
            # a sealed settle is {order, shop, sealed}: no unit. live_count() takes it off the count instead
            elif r["kind"] == "expire":
                for u in d.get("units") or []:
                    end.setdefault(u, r["ts"])
        return [(u, s, end.get(u)) for u, s in start.items()]

    def sealed_times(self):
        """gen3 #70: times of sealed settles ({order, shop, sealed}: the unit and amount are not on the ledger)."""
        return sorted(r["ts"] for r in self.ledger if r["kind"] == "settle" and not r["data"].get("unit"))

    def live_count(self, t, units=None, sealed=None):
        """Units live at t by the ledger, less the sealed settles before t (each took one unit we cannot name)."""
        units = self.live_units() if units is None else units
        sealed = self.sealed_times() if sealed is None else sealed
        n = sum(1 for _, s, e in units if s <= t and (e is None or e > t))
        return max(0, n - bisect.bisect_right(sealed, t))

    def inventory_now(self):
        """gen3 #70: .kit/inventory.json ({"at", "units": [...]}, GET /api/inventory as the kit last read it) is the
        source of truth for what is in stock now when it exists; metrics never reads /api/inventory itself."""
        inv = read_json(self.root / ".kit" / "inventory.json", None)
        if isinstance(inv, dict) and isinstance(inv.get("units"), list) and isinstance(inv.get("at"), (int, float)) \
                and inv["at"] <= self.now:
            return {u["unit"] for u in inv["units"] if isinstance(u, dict) and u.get("unit")}, inv["at"]
        return None, None

    # --- C2 ---
    def checkout_times(self):
        times = list(self.signed) + [t["ts"] for t in self.talk_rows if t["checkout"]]
        locks = read_json(self.root / "checkout_locks.json", {}) or {}
        for u, v in locks.items():
            if isinstance(v, list) and len(v) == 2 and isinstance(v[1], (int, float)):
                times.append(v[1])
        holds = read_json(self.root / ".kit" / "holds.json", {}) or {}
        for part in ("live", "released"):
            for h in (holds.get(part) or {}).values():
                if isinstance(h.get("signed_at"), (int, float)):
                    times.append(h["signed_at"])
        times += [r["ts"] for r in self.kind("settle")]  # a settle means a checkout was out
        return sorted(t for t in times if t <= self.now)

    def holds_now(self):
        """[(unit, since_ts, source)] for holds still standing now."""
        out = []
        holds = read_json(self.root / ".kit" / "holds.json", None)
        if isinstance(holds, dict):                     # gen3 kit: live holds (released ones are not holding)
            for u, h in (holds.get("live") or {}).items():
                until = h.get("hold_until")
                if isinstance(until, (int, float)) and until <= self.now:
                    continue                            # gen3 #70: past hold_until the kit releases it at its next read
                out.append((u, h.get("signed_at"), ".kit/holds.json"))
        locks = read_json(self.root / "checkout_locks.json", {}) or {}
        for u, v in locks.items():
            if isinstance(v, list) and len(v) == 2 and isinstance(v[1], (int, float)):
                out.append((u, v[1], "checkout_locks.json"))
        return [x for x in out if isinstance(x[1], (int, float))]

    def c2(self):
        times = self.checkout_times()
        last = times[-1] if times else None
        units = self.live_units()
        inv, inv_at = self.inventory_now()
        if inv is not None:                             # gen3 #70: the kit's inventory snapshot is the truth
            live_n, live_src = len(inv), f".kit/inventory.json ({kclock(inv_at)})"
            gone = {u for u, s, e in units if u not in inv}
        else:                                           # ledger, with sealed sales taken off the count
            live_n, live_src = self.live_count(self.now, units), "ledger"
            gone = {u for u, s, e in units if e is not None and e <= self.now}
        allh = sorted(self.holds_now(), key=lambda x: x[1])
        holds = [h for h in allh if h[0] not in gone]   # a lock on a sold or expired unit holds nothing back
        oldest = holds[0] if holds else None
        # thisjonghoon 12/07: a live hold with no "sent" row in .kit/sign-check.jsonl within 10 minutes of its signing
        # holds a unit for a checkout no customer has (12/07 08:04 mind said "issued", nothing was sent)
        sent = [(r.get("unit"), r.get("ts")) for r in jsonl(self.root / ".kit" / "sign-check.jsonl")
                if r.get("event") == "sent" and isinstance(r.get("ts"), (int, float))]
        unsent = [h for h in holds if not any(u == h[0] and h[1] - 60 <= t <= h[1] + 600 for u, t in sent)
                  and self.now - h[1] > 600]
        rows = [t for t in self.talk_rows if t["checkout"] and isinstance(t.get("ts"), (int, float)) and t["ts"] <= self.now]
        lastrow = max(rows, key=lambda t: t["ts"]) if rows else None
        return {
            "unsent_holds": len(unsent),
            "unsent_max_h": round((self.now - min(h[1] for h in unsent)) / 3600, 1) if unsent else 0.0,
            "last_talk_checkout": lastrow["ts"] if lastrow else None,
            "last_talk_checkout_match": lastrow.get("match") if lastrow else None,
            "last_checkout": last,
            "no_checkout_h": round((self.now - last) / 3600, 1) if last else None,
            "live_units": live_n,
            "live_source": live_src,
            "sealed_settles": len(self.sealed_times()),
            "hold_max_h": round((self.now - oldest[1]) / 3600, 1) if oldest else 0.0,
            "hold_unit": oldest[0] if oldest else None,
            "hold_source": oldest[2] if oldest else None,
            "holds": len(holds),
            "stale_locks": len(allh) - len(holds),
            "stale_max_h": round((self.now - allh[0][1]) / 3600, 1) if len(allh) > len(holds) else None,
        }

    def c2_line(self):
        c = self.c2()
        no = f"결제서 0장 {c['no_checkout_h']}시간" if c["no_checkout_h"] is not None else "결제서 기록 없음"
        hold = f"홀딩 최장 {c['hold_max_h']}시간({c['hold_unit']})" if c["hold_unit"] else "홀딩 없음"
        if c["stale_locks"]:
            hold += f", 팔렸거나 만료된 유닛의 잠금 {c['stale_locks']}개(최장 {c['stale_max_h']}시간)"
        if c["unsent_holds"]:
            hold += f", 손님에게 가지 않은 서명 홀딩 {c['unsent_holds']}개(최장 {c['unsent_max_h']}시간)"
        return f"{no} · {hold} · 살아 있는 유닛 {c['live_units']}개"

    # --- uptime (가동) ---
    def hours(self, a, b):
        """Per hour in [a, b): up, stock, paused, sellable."""
        units = self.live_units()
        sealed = self.sealed_times()
        changes = sorted({s for _, s, _ in units} | {g for _, _, g in units if g} | set(sealed))
        # gen3 (12/02): gen3 has no checkout pause; its start ends any gen2 pause state, so the 24 h window does not
        # report gen2's pause hours as a gen3 pause after the cutover
        g3 = read_json(self.root / ".kit" / "consolidate.json", {}).get("started") if (self.root / ".kit" / "consolidate.json").exists() else None
        events = sorted(([(float(g3), "issue")] if g3 else []) + [(t, "issue") for t in self.checkout_times()] +
                        [(t["ts"], "pause") for t in self.talk_rows if t["pause"] and not t["checkout"]])
        ev_ts = [e[0] for e in events]
        out = []
        h = a
        while h < b:
            e = min(h + 3600, b)
            i = bisect.bisect_left(self.alive, h - UP_GAP)
            up = i < len(self.alive) and self.alive[i] < e + UP_GAP and self._covered(h, e)
            # gen3 #70: a unit count (sealed sales off), checked at h and at every change inside the hour
            pts = [h] + changes[bisect.bisect_left(changes, h):bisect.bisect_left(changes, e)]
            stock = any(self.live_count(t, units, sealed) > 0 for t in pts)
            j = bisect.bisect_left(ev_ts, h)
            state = events[j - 1][1] if j > 0 else "issue"
            inside = [k for t, k in events[j:bisect.bisect_left(ev_ts, e)]]
            paused = state == "pause" and "issue" not in inside or (inside and inside[-1] == "pause" and "issue" not in inside)
            out.append({"h": h, "up": bool(up), "stock": stock, "paused": bool(paused), "gen2": bool(g3 and e <= float(g3)),
                        "sellable": bool(up and stock and not paused), "frac": (e - h) / 3600})
            h = e
        return out

    def _covered(self, a, b):
        """The kit was up across [a, b): no gap of UP_GAP or more between activity lines (or the edges)."""
        i = bisect.bisect_left(self.alive, a - UP_GAP)
        prev = None
        for x in self.alive[i:]:
            if x >= b + UP_GAP:
                break
            if prev is None and x - a >= UP_GAP:
                return False
            if prev is not None and x - prev >= UP_GAP and x > a and prev < b:
                return False
            prev = x
        return prev is not None and b - prev < UP_GAP

    @staticmethod
    def uptime(hours):
        tot = sum(h["frac"] for h in hours) or 1
        f = lambda k: round(100 * sum(h["frac"] for h in hours if h[k]) / tot)
        return {"sellable_pct": f("sellable"), "up_pct": f("up"), "stock_pct": f("stock"),
                "paused_h": round(sum(h["frac"] for h in hours if h["paused"]), 1),
                # gen3 (12/02): how much of that pause lies before the gen3 start (gen2 history in the 24 h window)
                "paused_gen2_h": round(sum(h["frac"] for h in hours if h["paused"] and h.get("gen2")), 1)}

    # --- tools, goal, nudges ---
    def new_tools(self, a, b):
        first = {}
        for r in self.forge:
            if r.get("passed") and r["tool"] not in first:
                first[r["tool"]] = r["ts"]
        return sum(1 for ts in first.values() if a <= ts < b)

    def goal(self):
        goal = (read_json(self.root / "agent.json", {}) or {}).get("goal") or ""
        revs = None
        try:
            since = int(self.now - 7 * 86400)
            log = subprocess.run(["git", "-C", str(self.root), "log", f"--since={since}", f"--until={int(self.now)}",
                                  "--format=%H", "--", "agent.json"], capture_output=True, text=True, timeout=30)
            revs = 0
            for c in log.stdout.split():
                def g(ref):
                    p = subprocess.run(["git", "-C", str(self.root), "show", f"{ref}:./agent.json"],
                                       capture_output=True, text=True, timeout=30)
                    try:
                        return json.loads(p.stdout).get("goal")
                    except ValueError:
                        return None
                if g(c) != g(c + "^"):
                    revs += 1
        except (OSError, subprocess.SubprocessError):
            pass
        return {"goal_chars": len(goal), "goal_revisions_7d": revs}

    # --- restock windows a 429 named (owner 12/02, for the A6 switch) ---
    def restock(self, a, b):
        """Windows named by a "supply is closed" 429 received in [a, b), each with what happened inside it."""
        named = defaultdict(list)
        for ts, o, c, action, line, dry in self.announce:
            if a <= ts < b and c > o:
                named[(o, c)].append((line, dry))
        n429 = len(named)
        for ts, o, c in getattr(self, "seen", []):      # thisjonghoon 12/12: windows read off /api/inventory
            if a <= ts < b and c > o:
                named.setdefault((o, c), []).append((None, False))
        supplies = [r["ts"] for r in self.ledger if r["kind"] == "supply"]
        rows = []
        for (o, c), lines in sorted(named.items()):
            if c > self.now:
                rows.append({"opens_at": o, "closes_at": c, "result": "not yet", "knocks": sum(1 for x, _ in lines if x)})
                continue
            inside = self.steps[bisect.bisect_left(self.step_ts, o):bisect.bisect_right(self.step_ts, c + 1)]
            if any(o - 5 <= t <= c + 5 for t in supplies):
                res = "supplied"
            elif any(x[2] for x in inside):
                res = "tried"
            elif any(x[3] for x in inside):
                res = "quote only"
            else:
                res = "missed awake" if inside else "missed asleep"
            rows.append({"opens_at": o, "closes_at": c, "result": res, "knocks": sum(1 for x, _ in lines if x),
                         "quote_429_only": any(x for x, _ in lines) and all(d for x, d in lines if x),
                         "steps_inside": len(inside),
                         "first_429_line": min((x for x, _ in lines if x), default=None)})
        done = [r for r in rows if r["result"] != "not yet"]
        k = Counter(r["result"] for r in done)
        mw = self.market_windows(a, b)              # thisjonghoon 12/03: windows seen from every shop's supply rows
        return {"market_windows": None if mw is None else len(mw),
                "market_supplied": None if mw is None else sum(1 for o, c in mw if any(o - 5 <= t <= c + 5 for t in supplies)),
                "named": len(done), "named_429": n429, "used": k["supplied"] + k["tried"], "supplied": k["supplied"], "tried": k["tried"],
                "quote_only": k["quote only"], "missed": k["missed awake"] + k["missed asleep"],
                "missed_asleep": k["missed asleep"], "not_yet": len(rows) - len(done),
                "missed_quote_429_only": sum(1 for r in done if r["result"].startswith("missed") and r["quote_429_only"]),
                "knocks": sum(1 for x in self.announce if a <= x[0] < b), "windows": rows}

    def market_windows(self, a, b, gap=600):
        """thisjonghoon 12/03 (morning read): "missed windows" counted only windows a 429 named to this shop, so a shop
        that never tries to buy shows 0 missed. The market opens one window for everyone, and every shop's supply row
        is on the public ledger: supply rows of all shops closer than `gap` seconds form one window [first, last].
        None when the market ledger was not read (offline)."""
        if not self.all_rows:
            return None
        ts = sorted(r["ts"] for r in self.all_rows if r.get("kind") == "supply" and a <= r.get("ts", 0) < b)
        out = []
        for t in ts:
            if out and t - out[-1][1] < gap:
                out[-1][1] = t
            else:
                out.append([t, t])
        return [tuple(x) for x in out]

    # --- data/personas.sqlite (owner 12/02) ---
    def personas(self, a, b):
        tools = set(self.persona_tools)
        calls = Counter(x[1] for x in self.steps if a <= x[0] < b and x[1] in tools)
        direct = Counter(x[1] for x in self.persona_args if a <= x[0] < b and x[1] not in tools)
        tests = Counter(r["tool"] for r in self.forge if a <= r["ts"] < b and r.get("tool") in tools)
        by_tool = {t: {"calls": n, "logic_has_path": True} for t, n in calls.items()}
        for t, n in direct.items():
            by_tool[t] = {"calls": n, "logic_has_path": False}   # the path came in the args
        return {"opens": sum(calls.values()) + sum(direct.values()), "by_tool": by_tool,
                "forge_tests": dict(tests), "tools_with_path": sorted(tools)}

    # --- one window ---
    def window(self, a, b):
        settles = self.kind("settle", a, b)
        exp = self.kind("expire", a, b)
        born = self.ledger[0]["ts"] if self.ledger else a
        hrs = self.hours(max(a, born), b) if b > born else []   # hours before the shop joined are not counted
        talk = [t for t in self.talk_rows if a <= t["ts"] < b]
        intent = [t for t in talk if t["intent"]]
        sent = [t for t in intent if t["checkout"]]
        acts = Counter(k for k, ts in self.acts if a <= ts < b)
        span = (b - a) / 3600
        return {
            "from": a, "to": b, "hours": round(span, 2),
            "settles": len(settles), "settles_per_h": round(len(settles) / span, 2) if span else 0,
            "sales_credits": sum((r["data"].get("amount") or 0) for r in settles if not r["data"].get("sealed")),
            "sealed_settles": sum(1 for r in settles if r["data"].get("sealed")),   # gen3 #70: amount unknown
            "sales_note": (f"봉인 {sum(1 for r in settles if r['data'].get('sealed'))}건, 금액 미상"
                           if any(r["data"].get("sealed") for r in settles) else ""),
            **self.uptime(hrs),
            "expired": sum(len(r["data"].get("units") or []) for r in exp),
            "expired_rows": len(exp),
            "expired_cost": sum(r["data"].get("cost") or 0 for r in exp),
            "forge_rows": sum(1 for r in self.forge if a <= r["ts"] < b),
            "new_tools": self.new_tools(a, b),
            "search": acts["search"], "forge": acts["forge"],
            "nudges": sum(1 for r in self.nudges if a <= r["ts"] < b),
            "talk": len(talk), "intent": len(intent), "intent_with_checkout": len(sent),
            "intent_checkout_match": sum(1 for t in sent if t.get("match") is True),     # 12/07
            "intent_checkout_unsure": sum(1 for t in sent if t.get("match") is None),
            "delivery_pct": round(100 * len(sent) / len(intent)) if intent else None,
            "intent_paused": sum(1 for t in intent if t["pause"] and not t["checkout"]),
            # 12/14: the same C3 over asks the reply could sell something for (STOCK_YES)
            "intent_stocked": sum(1 for t in intent if t.get("stocked") or t["checkout"]),
            "intent_stocked_with_checkout": len(sent),
            "checkout_sources": dict(Counter(t["source"] for t in sent)),
            "restock": {k: v for k, v in self.restock(a, b).items() if k != "windows"},
            "personas": self.personas(a, b),
            "model": self.model(a, b),
        }

    # --- model path (decision-model.md 5: is speed the bottleneck?) ---
    def model(self, a, b):
        """Model calls in [a, b): count, busy share overall and per KST clock hour, median secs; busy replies."""
        calls = [(t, s) for t, s in self.calls if a <= t < b]
        busy = defaultdict(float)
        for t, s in calls:
            x, end = t, min(t + s, b)
            while x < end:
                h = x - (x % 3600)                      # KST is UTC+9, so clock hours line up with epoch hours
                y = min(h + 3600, end)
                busy[h] += y - x
                x = y
        # thisjonghoon 12/07: only clock hours wholly inside [a, b); a few minutes of the current hour made p90 jump
        # (12/06 09:00 run 93.4 % vs 09:03 run 37.0 %; 12/07 95.8 % vs 26.6 %)
        per_h = sorted(100 * v / 3600 for h, v in busy.items() if h >= a and h + 3600 <= b)
        secs = sorted(s for _, s in calls)
        talk = [t for t in self.talk if a <= t.get("ts", 0) < b]
        nbusy = sum(1 for t in talk if any(b in str(t.get("reply") or "") for b in BUSY_REPLY))
        pct = lambda xs, q: round(xs[min(len(xs) - 1, int(q * len(xs)))], 1) if xs else None
        return {"calls": len(calls), "busy_pct": round(100 * sum(busy.values()) / (b - a), 1) if b > a else 0,
                "busy_h_p90": pct(per_h, 0.9), "busy_h_max": round(per_h[-1], 1) if per_h else None,
                "desk_p50": pct(secs, 0.5), "desk_p90": pct(secs, 0.9),
                "busy_replies": nbusy, "busy_reply_pct": round(100 * nbusy / len(talk), 1) if talk else None}

    def front(self, a, b):
        """12/10 front.decide in [a, b): decision calls, what the kit did with them, errors, median seconds, cost; and
        busy replies by arm (logs/talk.jsonl front_arm: run = the kit acted on the decision, hold/shadow = it did
        not), with the median wait_secs of each arm. None when no decision was asked for in the window."""
        rows = [r for r in self.decisions if a <= r["ts"] < b]
        if not rows:
            return None
        secs = sorted(float(r["secs"]) for r in rows if isinstance(r.get("secs"), (int, float)))
        acted = defaultdict(int)
        for r in rows:
            acted[str(r.get("acted") or "?").split(":")[0] if str(r.get("acted") or "").startswith("error")
                  else str(r.get("acted") or "?")] += 1
        arms = {}
        for t in self.talk:
            if a <= t.get("ts", 0) < b and t.get("front_arm"):
                x = arms.setdefault(t["front_arm"], {"n": 0, "busy": 0, "waits": []})
                x["n"] += 1
                x["busy"] += any(w in str(t.get("reply") or "") for w in BUSY_REPLY)
                if isinstance(t.get("wait_secs"), (int, float)):
                    x["waits"].append(t["wait_secs"])
        for x in arms.values():
            w = sorted(x.pop("waits"))
            x["busy_pct"] = round(100 * x["busy"] / x["n"], 1) if x["n"] else None
            x["wait_p50"] = w[len(w) // 2] if w else None
        return {"calls": len(rows), "first_look": sum(1 for r in rows if str(r.get("acted") or "").startswith("first_look")),
                "errors": sum(1 for r in rows if str(r.get("acted") or "").startswith("error")),
                "acted": dict(acted), "secs_p50": secs[len(secs) // 2] if secs else None,
                "secs_p95": secs[min(len(secs) - 1, int(0.95 * len(secs)))] if secs else None,
                "cost": round(sum(float(r.get("cost") or 0) for r in rows), 5), "arms": arms}

    def days(self, first, last):
        out = []
        d = first
        while d <= last:
            a = dt.datetime(d.year, d.month, d.day, tzinfo=KST).timestamp()
            out.append((d.strftime("%m/%d"), self.window(a, min(a + 86400, self.now))))
            d += dt.timedelta(days=1)
        return out


# ---------- output ----------

def report(shop, days):
    last24 = shop.window(shop.now - 86400, shop.now)
    g = shop.goal()
    lines = [f"# {shop.name} 지표 · {kclock(shop.now)} KST 기준",
             f"원장: {shop.ledger_source}; 이 가게 행 {len(shop.ledger)}개" + (f" ⚠ {shop.ledger_note}" if shop.ledger_note else ""),
             "", "C2 " + shop.c2_line(), "",
             "| 날짜 | 정산 | 시간당 | 판매 가능 % | 만료(유닛) | 만료 원가 | forge 행 | 새 도구 | 검색:forge | 넛지 | 구매 의사 | 결제서 실림 | 안 산 창/알게 된 창 | personas | 모델 가동 % (시간 p90) | busy 답 | 데스크 p50 |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, w in days + [("최근 24시간", last24)]:
        dp = f"{w['intent_with_checkout']}/{w['intent']}" + (f" ({w['delivery_pct']}%)" if w["intent"] else "")
        if w["intent_with_checkout"]:                   # 12/07: how many of those checkouts were for the item asked for
            dp += f" · 맞음 {w['intent_checkout_match']}" + (f"(판정 못함 {w['intent_checkout_unsure']})" if w["intent_checkout_unsure"] else "")
        if w["intent"] and w.get("intent_stocked") is not None:       # 12/14: over asks with something in stock
            dp += f" · 재고 있던 문의 {w['intent_stocked_with_checkout']}/{w['intent_stocked']}"
        if shop.talk and w["to"] <= shop.talk[0]["ts"]:
            dp = "기록 전"                               # logs/talk.jsonl begins 11/26 in gen2
        st = f"{w['settles']} (봉인 {w['sealed_settles']}, 금액 미상)" if w["sealed_settles"] else w["settles"]
        lines.append(f"| {name} | {st} | {w['settles_per_h']} | {w['sellable_pct']} | {w['expired']} | "
                     f"{w['expired_cost']:,} | {w['forge_rows']} | {w['new_tools']} | {w['search']}:{w['forge']} | "
                     f"{w['nudges']} | {w['intent']} | {dp} | {window_cell(w['restock'])} | "
                     f"{w['personas']['opens']} | {model_cells(w['model'])} |")
    tot = {"search": sum(1 for k, _ in shop.acts if k == "search"), "forge": sum(1 for k, _ in shop.acts if k == "forge")}
    lines += ["", f"goal {g['goal_chars']:,}자, 최근 7일 goal 개정 {g['goal_revisions_7d']}회 · "
                  f"전체 검색:forge {tot['search']}:{tot['forge']}",
              f"판매 가능 % 내역(최근 24시간): 키트 가동 {last24['up_pct']}%, 재고 있음 {last24['stock_pct']}%, "
              f"결제 중지 {last24['paused_h']}시간" + (f"(그중 {last24['paused_gen2_h']}시간은 3세대 전환 전 2세대)" if last24.get('paused_gen2_h') else ""),
              "도매 창(기록 전체): " + restock_line(shop.restock(0, shop.now)),
              "personas.sqlite(기록 전체): " + persona_line(shop.personas(0, shop.now)),
              reopen_line(days)]
    fl = front_line(shop.front(shop.now - 86400, shop.now))   # thisjonghoon 12/10: only once a decision was asked for
    if fl:
        lines.insert(len(lines) - 1, fl)                 # the reopen line stays last
    return "\n".join(lines)


def front_line(f):
    """12/10 front.decide, last 24 h, one line: calls, first looks run, errors, median seconds, cost, busy by arm."""
    if not f:
        return ""
    arms = " · ".join(f"{k} arm busy {v['busy']}/{v['n']}" + (f" ({v['busy_pct']}%)" if v["n"] else "")
                      + (f", 대기 p50 {v['wait_p50']}초" if v["wait_p50"] is not None else "")
                      for k, v in sorted(f["arms"].items()))
    return (f"front(최근 24시간): decision 호출 {f['calls']}, first_look 실행 {f['first_look']}, 오류 {f['errors']}, "
            f"p50 {f['secs_p50']}초(p95 {f['secs_p95']}초), 비용 ${f['cost']}" + (f" · {arms}" if arms else ""))


def model_cells(m):
    """The three model columns: busy % (hourly p90), busy replies (% of messages), desk median secs."""
    dash = lambda v, f: "-" if v is None else f.format(v)
    return (f"{m['busy_pct']} ({dash(m['busy_h_p90'], '{}')}) | {m['busy_replies']}"
            f"{dash(m['busy_reply_pct'], ' ({}%)') if m['busy_replies'] else ''} | {dash(m['desk_p50'], '{}초')}")


def reopen_line(days):
    """decision-model.md 5: is any condition to reopen the local/small-model question met in these days?"""
    hit = []
    for name, w in days:
        m = w["model"]
        if m["busy_h_p90"] is not None and m["busy_h_p90"] > REOPEN_BUSY_P90:
            hit.append(f"{name} 모델 가동 시간 p90 {m['busy_h_p90']}% > {REOPEN_BUSY_P90}%")
        if m["busy_reply_pct"] is not None and m["busy_reply_pct"] > REOPEN_BUSY_REPLY:
            hit.append(f"{name} busy 답 {m['busy_reply_pct']}% > {REOPEN_BUSY_REPLY}%")
    slow = [(name, w["model"]["desk_p50"]) for name, w in days]
    for (n1, p1), (n2, p2) in zip(slow, slow[1:]):
        if p1 is not None and p2 is not None and p1 > REOPEN_DESK_P50 and p2 > REOPEN_DESK_P50:
            hit.append(f"{n1}~{n2} 데스크 p50 {p1}·{p2}초 > {REOPEN_DESK_P50}초")
    return ("decision 모델 재검토 조건(research/decision-model.md 5절): "
            + ("; ".join(hit) if hit else "걸린 것 없음"))


def window_cell(r):
    """thisjonghoon 12/03: the table cell: windows a 429 named (missed/named), then the market's windows this shop bought in."""
    cell = f"{r['missed']}/{r['named']}"
    if r.get("market_windows") is not None:
        cell += f" · 시장 {r['market_windows']}창 중 매입 {r['market_supplied']}"
    return cell


def restock_line(r):
    s = ((f"시장이 연 창(모든 가게의 supply 행) {r['market_windows']}개 중 이 가게가 매입한 창 {r['market_supplied']}개 · "
          if r.get("market_windows") is not None else "") +
         f"알게 된 창(429·재고 조회) {r['named']}개 중 창 안에서 supply 시도 {r['used']}개(매입 {r['supplied']}, 실패한 시도 {r['tried']}), "
         f"사지 않은 창 {r['missed']}개(잠들어 있던 창 {r['missed_asleep']}, dry 견적의 429로만 알게 된 창 "
         f"{r['missed_quote_429_only']}), 견적만 {r['quote_only']}개")
    return s + (f", 아직 안 열린 창 {r['not_yet']}개" if r["not_yet"] else "") + f" · 429 응답 {r['knocks']}회"


def persona_line(p):
    if not p["opens"] and not p["tools_with_path"]:
        return "연 호출 0회, 경로가 들어 있는 도구 없음"
    tools = ", ".join(f"{t} {v['calls']}회" + ("" if v["logic_has_path"] else "(인자로 경로)")
                      for t, v in sorted(p["by_tool"].items(), key=lambda x: -x[1]["calls"])) or "없음"
    tests = sum(p["forge_tests"].values())
    return (f"연 호출 {p['opens']}회({tools}) · logic.py에 경로가 든 도구 {len(p['tools_with_path'])}개"
            + (f" · forge 시험 {tests}회" if tests else ""))


def digest(shop, a=None, b=None):
    """C3 for the 21:00 digest: today 00:00 KST to now. Facts the agent can read; no advice."""
    b = b or shop.now
    if a is None:
        d = dt.datetime.fromtimestamp(b, KST)
        a = dt.datetime(d.year, d.month, d.day, tzinfo=KST).timestamp()
    w = shop.window(a, b)
    span = f"{kclock(a)}~{dt.datetime.fromtimestamp(b, KST).strftime('%H:%M')}"
    if not w["intent"]:
        s = f"{span} 사겠다는 뜻이 담긴 메시지는 없었다."
    else:
        s = (f"{span} 사겠다는 뜻이 담긴 메시지 {w['intent']}건 중 결제서(checkout_jwt)가 실린 답은 "
             f"{w['intent_with_checkout']}건({w['delivery_pct']}%)이다.")
        miss = w["intent"] - w["intent_with_checkout"]
        if miss and w["intent_paused"]:
            s += f" 실리지 않은 {miss}건 중 {w['intent_paused']}건은 결제서 발급을 멈췄다는 답이었다."
    sealed = f"(봉인 {w['sealed_settles']}건, 금액 미상)" if w["sealed_settles"] else ""
    s += (f" 같은 시간 정산 {w['settles']}건{sealed}, 만료 {w['expired']}유닛(원가 {w['expired_cost']:,} credits)."
          f" 결제서 판정은 대화 기록 기준이며 구매 의사 판정은 단순 단어 규칙이다.")
    p = w["personas"]                                   # owner 12/02: one line on the persona file
    if p["opens"]:
        tools = ", ".join(f"{t} {v['calls']}회" for t, v in sorted(p["by_tool"].items(), key=lambda x: -x[1]["calls"]))
        s += f"\n같은 시간 data/personas.sqlite를 연 도구 호출은 {p['opens']}회다({tools})."
    else:
        s += "\n같은 시간 data/personas.sqlite를 연 도구 호출은 없었다."
    return s


def alert(shop):
    c = shop.c2()
    hit = []
    if c["live_units"] and (c["no_checkout_h"] is None or c["no_checkout_h"] >= ALERT_NO_CHECKOUT_H):
        hit.append("no_checkout")
    if c["hold_max_h"] >= ALERT_HOLD_H:
        hit.append("hold")
    return ("[Round 4 감시] " + shop.c2_line()) if hit else ""


# ---------- by flag (gen3 F: switchback, owner 12/02) ----------

BEFORE_LOG = "(기록 전)"                          # a flag's value before logs/flags.jsonl first names it


def flag_spans(root, flag, a, b, burn=0):
    """gen3 F: [(value, from, to)] of one flag over [a, b) from logs/flags.jsonl ({ts, flag, from, to, source}).
    burn: seconds dropped from the start of every span after a change (carry-over from the other value)."""
    rows = sorted((r for r in jsonl(Path(root) / "logs" / "flags.jsonl")
                   if r.get("flag") == flag and isinstance(r.get("ts"), (int, float))), key=lambda r: r["ts"])
    cur, t, spans = BEFORE_LOG, a, []
    for r in rows:
        if r["ts"] <= a:
            cur = r.get("to")
    for r in rows:
        if a < r["ts"] < b and r.get("to") != cur:
            spans.append((cur, t, r["ts"]))
            cur, t = r.get("to"), r["ts"]
    spans.append((cur, t, b))
    out = []
    for i, (v, x, y) in enumerate(spans):
        x2 = x + burn if i > 0 or x > a else x          # the first span did not start with a change
        if y - x2 >= 60:
            out.append((v, x2, y))
    return out


def by_flag(shop, flag, a, b, burn=0):
    """gen3 F: the window numbers per span of one flag's value, and summed per value (rates over the summed hours)."""
    spans = [(v, shop.window(x, y)) for v, x, y in flag_spans(shop.root, flag, a, b, burn)]
    groups = {}
    for v, w in spans:
        k = json.dumps(v, ensure_ascii=False) if v != BEFORE_LOG else v
        g = groups.setdefault(k, Counter())
        g["spans"] += 1
        for f in ("hours", "settles", "sales_credits", "expired", "expired_cost", "intent", "intent_with_checkout",
                  "forge_rows", "search", "forge", "nudges"):
            g[f] += w[f]
        g["sellable_h"] += w["hours"] * w["sellable_pct"] / 100
        g["named"] += w["restock"]["named"]
        g["missed"] += w["restock"]["missed"]
    summary = {}
    for k, g in groups.items():
        h = g["hours"] or 1e-9
        summary[k] = dict(g, hours=round(g["hours"], 2), settles_per_h=round(g["settles"] / h, 3),
                          sellable_pct=round(100 * g["sellable_h"] / h), expired_cost_per_day=round(g["expired_cost"] / h * 24),
                          delivery_pct=round(100 * g["intent_with_checkout"] / g["intent"]) if g["intent"] else None)
        summary[k].pop("sellable_h")
    return {"flag": flag, "from": a, "to": b, "burn_s": burn,
            "spans": [{"value": v, "from": w["from"], "to": w["to"], "hours": w["hours"], "settles": w["settles"],
                       "sellable_pct": w["sellable_pct"]} for v, w in spans],
            "by_value": summary}


def by_flag_report(r):
    lines = [f"# 플래그 {r['flag']} 값별 지표 · {kclock(r['from'])} ~ {kclock(r['to'])} KST"
             + (f" · 바뀐 뒤 {r['burn_s'] // 60}분은 뺌" if r["burn_s"] else ""), "",
             "| 값 | 구간 | 시간 | 정산 | 시간당 | 판매 가능 % | 만료(유닛) | 만료 원가/일 | 결제서 실림 | 안 산 창/알게 된 창 | forge 행 | 검색:forge | 넛지 |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, g in r["by_value"].items():
        dp = f"{g['intent_with_checkout']}/{g['intent']}" + (f" ({g['delivery_pct']}%)" if g["intent"] else "")
        lines.append(f"| {k} | {g['spans']} | {g['hours']} | {g['settles']} | {g['settles_per_h']} | {g['sellable_pct']} | "
                     f"{g['expired']} | {g['expired_cost_per_day']:,} | {dp} | {g['missed']}/{g['named']} | "
                     f"{g['forge_rows']} | {g['search']}:{g['forge']} | {g['nudges']} |")
    lines += ["", "구간:"] + [f"- {kclock(x['from'])} ~ {kclock(x['to'])} ({x['hours']}h): "
                             f"{json.dumps(x['value'], ensure_ascii=False) if x['value'] != BEFORE_LOG else BEFORE_LOG}, "
                             f"정산 {x['settles']}, 판매 가능 {x['sellable_pct']}%" for x in r["spans"]]
    lines.append("시간당·%·원가/일은 값별로 합친 시간에 대한 비율이다. 구간이 짧거나 시간대가 다르면 비교가 기울어진다.")
    return "\n".join(lines)


# ---------- by arm (thisjonghoon 12/09: the agent's own experiment, zero-downtime-flags.md B안) ----------

ARM_MIN = 30                                       # settlements per arm before a comparison sentence is written


def by_arm(shop):
    """The running or last experiment (.kit/experiments-state.json) split by arm: customers who wrote, messages,
    answers with a checkout, settlements, credits and repeat customers (2+ settlements, or messages on 2+ days).
    A settlement's arm is the buyer's arm (ops.arm_of on the buyer's name), the same split the kit used."""
    st = read_json(shop.root / ".kit" / "experiments-state.json", None)
    if not st or not st.get("arms"):
        return None
    try:
        import ops
    except ImportError:
        return None
    a = float(st.get("start") or 0)
    b = min(float(st.get("closed") or st.get("until") or shop.now), shop.now)
    arms = {k: Counter() for k in st["arms"]}
    who, days = defaultdict(set), defaultdict(set)
    for t in shop.talk:
        arm = (t.get("arm") or {}) if isinstance(t.get("arm"), dict) else {}
        if arm.get("exp") != st.get("name") or arm.get("arm") not in arms or not (a <= t.get("ts", 0) < b):
            continue
        g = arms[arm["arm"]]
        g["messages"] += 1
        g["with_checkout"] += 1 if t.get("checkout") else 0
        who[arm["arm"]].add(t.get("from"))
        days[(arm["arm"], t.get("from"))].add(time.strftime("%Y%m%d", time.localtime(t["ts"])))
    buys = defaultdict(int)
    for r in shop.kind("settle", a, b):
        buyer = (r.get("data") or {}).get("buyer")
        if not buyer:
            continue
        arm = ops.arm_of(st["name"], st["arms"], buyer)
        arms[arm]["settles"] += 1
        arms[arm]["credits"] += int((r.get("data") or {}).get("amount") or 0)
        buys[(arm, buyer)] += 1
        who[arm].add(buyer)
    for arm, g in arms.items():
        g["customers"] = len(who[arm] - {None})
        g["repeat"] = sum(1 for c in who[arm] if buys[(arm, c)] >= 2 or len(days[(arm, c)]) >= 2)
    small = min(g["settles"] for g in arms.values()) < ARM_MIN
    return {"name": st.get("name"), "from": a, "to": b, "closed": bool(st.get("closed")),
            "values": st["arms"], "by_arm": {k: dict(v) for k, v in arms.items()}, "sample_small": small,
            "note": (f"표본 부족: 후보마다 정산 {ARM_MIN}건이 넘어야 비교 문장을 씁니다" if small else None)}


def by_arm_line(r):
    """One line for the digest (English, like the rest of the agent's files)."""
    if not r:
        return None
    parts = [f"{k}: {g.get('customers', 0)} customers, {g.get('settles', 0)} settlements, {g.get('repeat', 0)} repeat"
             for k, g in r["by_arm"].items()]
    tail = f" (too few to compare: fewer than {ARM_MIN} settlements in an arm)" if r["sample_small"] else ""
    return f"experiment {r['name']} ({'closed' if r['closed'] else 'running'}): " + "; ".join(parts) + tail


# ---------- replays (--check) ----------

def check(shop, root_incidents, dash):
    """1) false_zero_settlements: at each incident's time, the last-500-rows read the gen1 tool did vs this script.
       2) the dashboard's daily numbers (11/24-12/01)."""
    if shop.all_rows is None:
        raise SystemExit("--check needs the market ledger (not --offline)")
    rows = shop.all_rows
    seqs_ts = [r["ts"] for r in rows]
    inc = [r for r in jsonl(root_incidents) if r.get("kind") == "false_zero_settlements"]
    ok = 0
    out = ["## false_zero_settlements 재현", "",
           "| incident | 시각 | 끝 500행 재구성(참고) | metrics.py | 사례 기록 | 맞음 |", "|---|---|---|---|---|---|"]
    for r in inc:
        t = r["epoch"]
        n = bisect.bisect_right(seqs_ts, t)
        tail = shop_rows(rows[max(0, n - PAGE):n], shop.name)
        old = sum(1 for x in tail if x["kind"] == "settle" and t - 86400 <= x["ts"] < t)
        new = sum(1 for x in shop.ledger if x["kind"] == "settle" and t - 86400 <= x["ts"] < t)
        # what the incident says the local ledger held then (its number, or the watch's copy for the one without)
        said = re.search(r"정산 (\d+)건", r["description"])
        want = int(said.group(1)) if said else sum(1 for x in shop.local if x.get("kind") == "settle"
                                                    and t - 86400 <= x["ts"] < t)
        good = new == want                              # the old column is a reconstruction, for reading only
        ok += good
        out.append(f"| {r['id']} | {kclock(t)} | {old} | {new} | {want} | {'○' if good else '✗'} |")
    out += ["", f"맞음 {ok}/{len(inc)}", ""]
    days = shop.days(dt.date(2026, 11, 24), dt.date(2026, 12, 1))
    got = {"settle": [w["settles"] for _, w in days], "expire": [w["expired_rows"] for _, w in days],
           "forge": [w["forge_rows"] for _, w in days]}
    out += ["## 대시보드 수치 대조 (11/24~12/01)", "", "| 항목 | 대시보드 | metrics.py | 같음 |", "|---|---|---|---|"]
    for k in got:
        out.append(f"| {k} | {dash[k]} | {got[k]} | {'○' if dash[k] == got[k] else '✗'} |")
    return "\n".join(out), ok == len(inc) and all(dash[k] == got[k] for k in got)


DASHBOARD = {"settle": [8, 9, 11, 1, 3, 1, 0, 0], "expire": [0, 2, 17, 30, 17, 25, 26, 21],
             "forge": [13, 30, 28, 26, 66, 234, 197, 255]}


def gen_days(shop, start):
    """{MM/DD: window} from a generation's start to now: KST days, the first one clipped to begin at start (12/03 audit)."""
    out, a = {}, start
    while a < shop.now:
        d = dt.datetime.fromtimestamp(a, KST)
        b = (dt.datetime(d.year, d.month, d.day, tzinfo=KST) + dt.timedelta(days=1)).timestamp()
        out[d.strftime("%m/%d")] = shop.window(a, min(b, shop.now))
        a = b
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--shop", default=str(Path(__file__).resolve().parent.parent), help="the shop folder")
    ap.add_argument("--name", help="the shop's market name (default: from logs/ledger.jsonl)")
    ap.add_argument("--market", default=MARKET)
    ap.add_argument("--cache", help="keep the paged ledger here (jsonl) and read only new rows next time")
    ap.add_argument("--offline", action="store_true", help="logs/ledger.jsonl only")
    ap.add_argument("--archive", default=os.environ.get("METRICS_ARCHIVE"),
                    help="gen2 archive outside the shop (failure-lab/, auto_checkout.jsonl), after the cutover")
    ap.add_argument("--now", type=float, help="epoch to measure at (default: now)")
    ap.add_argument("--days", type=int, default=8)
    ap.add_argument("--gen-start", type=float, metavar="TS",   # 12/03 audit: added, default output unchanged
                    help="with --json: also a gen_days key, the KST days from this generation's start; the first day "
                         "begins at TS, not at midnight, so the switch day does not mix two generations")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--json", action="store_true")
    g.add_argument("--digest", action="store_true")
    g.add_argument("--alert", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--sample", type=int)
    ap.add_argument("--by-flag", metavar="FLAG", help="gen3 F: split the numbers by this flag's value over --days, "
                    "from logs/flags.jsonl (with --json: a by_flag key)")
    ap.add_argument("--burn", type=float, default=0, metavar="MIN",
                    help="with --by-flag: drop the first MIN minutes after each change")
    a = ap.parse_args()
    shop = Shop(a.shop, a.name, a.market, a.cache, a.offline, a.now, a.archive)
    today = dt.datetime.fromtimestamp(shop.now, KST).date()
    days = shop.days(today - dt.timedelta(days=a.days - 1), today)
    bf = None
    if a.by_flag:                                       # gen3 F
        d0 = today - dt.timedelta(days=a.days - 1)
        bf = by_flag(shop, a.by_flag, dt.datetime(d0.year, d0.month, d0.day, tzinfo=KST).timestamp(), shop.now,
                     int(a.burn * 60))
    if bf and not a.json:
        print(by_flag_report(bf))
    elif a.digest:
        print(digest(shop))
    elif a.alert:
        line = alert(shop)
        if line:
            print(line)
    elif a.json:
        print(json.dumps({"shop": shop.name, "now": shop.now, "ledger": shop.ledger_source, "c2": shop.c2(),
                          "goal": shop.goal(), "last24h": shop.window(shop.now - 86400, shop.now),
                          "restock_all": shop.restock(0, shop.now), "personas_all": shop.personas(0, shop.now),
                          "front_24h": shop.front(shop.now - 86400, shop.now),
                          "days": dict(days), **({"by_flag": bf} if bf else {}),
                          **({"gen_days": gen_days(shop, a.gen_start)} if a.gen_start else {})},
                         ensure_ascii=False, indent=1))
    elif a.check:
        inc = shop.gen2_file("failure-lab/incidents.jsonl")
        if not inc.exists():
            raise SystemExit(f"--check needs failure-lab/incidents.jsonl: not at {inc} (pass --archive <gen2 archive folder>)")
        text, good = check(shop, inc, DASHBOARD)
        print(text)
        sys.exit(0 if good else 1)
    elif a.sample:
        talk = {t["_line"]: t for t in shop.talk}
        pos = [r for r in shop.talk_rows if r["intent"]]          # precision: a sample of what the rule calls intent
        rows = random.Random(20261202).sample(pos, min(a.sample, len(pos)))
        for r in sorted(rows, key=lambda r: r["line"]):
            print(json.dumps({"line": r["line"], "intent": r["intent"], "checkout": r["checkout"],
                              "source": r["source"], "text": talk[r["line"]]["text"][:220]}, ensure_ascii=False))
    else:
        print(report(shop, days))


if __name__ == "__main__":
    main()
