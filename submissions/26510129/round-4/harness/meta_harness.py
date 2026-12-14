#!/usr/bin/env python3
"""Meta-harness for the Round 4 shop (마을곳간 / jiseokkk), 12-07 -> 12-09 00:00. Standard library + the claude CLI.

    setsid nohup python3 harness/meta_harness.py --until "2026-12-09 00:00" >> harness/out/harness.log 2>&1 < /dev/null &
    python3 harness/meta_harness.py --once        # one snapshot + one report, then exit (test)

What it does, and only this:
  every 60 s    health: run.sh status, agent-kit.log age, model-call failures. Keeps the agent up ("끊기지 않게", user
                12-07 01:45): supervisor down at two checks in a row -> `NO_APP_TUNNEL=1 ./run.sh start` (at most once per
                10 min); log silent 20 min, or our shop missing / agent card not answering at two snapshots in a row ->
                run.sh stop + start (at most once per 30 min). Nothing else acts on the market or the agent.
  every 10 min  snapshot -> out/snapshots.jsonl: Maroo wallets of us and rivals, board ranks, our stock and rice shelf
                (/api/shops), balance and stock value at cost (the agent's last shop_ops_read), our settles and supply
                buys since the last snapshot (public ledger, sealed rows included). Alert rules -> out/alerts.log.
  every hour    a digest of facts built by code -> Haiku (claude -p --model haiku, no tools, no files, no session) turns it
                into a Korean report -> out/reports/report-MMDD-HH.md and out/latest.md. Haiku is told not to interpret
                or recommend; a reply that carries numbers not in the digest is thrown away and the digest is the report.
  every 10 min  tool audit (added 12-08, harness/tool_audit.py): scores the agent's tools and writes lifecycle tickets to
                out/tool_audit.json under the owner's rules in harness/tool_policy.json; the agent reads them with its own
                forged tool_maintenance and does any retire or repair itself with forge_tool. The report gets the section.
  every 2 min   app/feed.json for the owner's mini app (added 12-08, harness/app_feed.py): market, journal, shelf, tools.
Analysis and recommendations are Claude Code's job in the chat (its scheduled checks read these files), not this program's.
It never reads the claim code, .kit/llm.env or the kit stdout log (which holds the app access code).
Made 12-07 01:40 after the user asked for a monitoring and analysis meta-harness until Tuesday, with Haiku only writing
the reports ("하이쿠는 딱 보고서 만드는 역할만 하고 너가 주기적으로 분석해서 나한테 알려줘").
"""
import argparse, collections, datetime, importlib, json, os, re, subprocess, sys, tempfile, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tool_audit                                       # noqa: E402  (harness/tool_audit.py, same folder)
import app_feed                                         # noqa: E402  (harness/app_feed.py: app/feed.json for the mini app)

R4 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(R4, "harness", "out")
MARKET, RPC, SKEW = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io", 395
UA = {"user-agent": "market-study/1.0"}
ME, RICE = "jiseokkk", "G08f8a849"
WATCH = ["jiseokkk", "yeonsong2", "정직한 Daintlab마트", "SUNGJINHO", "아마-ZONE", "yms979", "Kiro Select 가구·가전", "seochanit"]
GOAL, GOAL_AT = 10_000_000, datetime.datetime(2026, 12, 8, 19, 0).timestamp()
CACHE = os.path.expanduser("~/Desktop/han/agent-market/harness-cache/ledger.json")
HAIKU = ["claude", "-p", "--model", "haiku", "--effort", "low", "--max-budget-usd", "0.03", "--tools", "",
         "--setting-sources", "", "--safe-mode", "--strict-mcp-config", "--disable-slash-commands",
         "--permission-prompts", "none", "--prompt-suggestions", "false", "--no-session-persistence"]
HAIKU_SYSTEM = ("너는 상점 운영 보고서 작성기다. 사용자가 주는 숫자 요약만 사용해 한국어 마크다운 보고서를 쓴다. "
                "규칙: 숫자를 바꾸거나 새 숫자를 계산하거나 만들지 않는다(요약에 있는 숫자를 그대로 옮긴다). "
                "해석, 원인 추측, 예측, 추천을 하지 않는다. 형식: '# 마을곳간 보고서 <시각>' 제목, '요약' 사실 3줄, "
                "표 3개(자금 / 판매·매입 / 경쟁 가게), '알림' 목록(없으면 '없음'). 전체 1,800자 이내.")
hm = lambda t: time.strftime("%H:%M", time.localtime(t))


def log(*a):
    print(time.strftime("%m-%d %H:%M:%S"), *a, flush=True)


def get(path, timeout=60):
    return json.load(urllib.request.urlopen(urllib.request.Request(MARKET + path, headers=UA), timeout=timeout))


def balance(addr):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [addr, "latest"]}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    return int(json.load(urllib.request.urlopen(req, timeout=30))["result"], 16) / 1e15


_blocks = {}


def wallets_at(t, pubkeys):
    """Wallets at time t from the chain (block found by binary search, cached per minute), for when no snapshot is near t."""
    def rpc(method, params):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
        return json.load(urllib.request.urlopen(req, timeout=30))["result"]
    key = int(t // 60)
    if key not in _blocks:
        lo, hi = 1, int(rpc("eth_blockNumber", []), 16)
        while lo < hi:
            m = (lo + hi) // 2
            if int(rpc("eth_getBlockByNumber", [hex(m), False])["timestamp"], 16) < t:
                lo = m + 1
            else:
                hi = m
        _blocks[key] = lo
    return {"ts": t, "wallet": {n: round(int(rpc("eth_getBalance", [a, hex(_blocks[key])]), 16) / 1e15) for n, a in pubkeys.items()}}


def alert(text, st, key=None):
    """One line in out/alerts.log; the same key is not repeated within 2 h."""
    key = key or text[:40]
    if time.time() - st["alerted"].get(key, 0) < 7200:
        return
    st["alerted"][key] = time.time()
    with open(os.path.join(OUT, "alerts.log"), "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%m-%d %H:%M')} ALERT {text}\n")
    log("ALERT", text)


class Ledger:
    """The public ledger, last 80 h in memory, refreshed incrementally; URL -> shop name from join rows."""

    def __init__(self):
        rows = json.load(open(CACHE)) if os.path.exists(CACHE) else []
        self.u2n = {r["data"]["url"].rstrip("/"): r["data"]["name"] for r in rows
                    if r["kind"] == "join" and r["data"].get("role") == "shop" and r["data"].get("url")}
        self.seq = rows[-1]["seq"] if rows else 0
        self.rows = [r for r in rows if r["ts"] > time.time() - 80 * 3600]
        del rows
        self.update()

    def update(self):
        while True:
            page = get(f"/api/ledger?after={self.seq}", 90)
            for r in page:
                if r["kind"] == "join" and r["data"].get("role") == "shop" and r["data"].get("url"):
                    self.u2n[r["data"]["url"].rstrip("/")] = r["data"]["name"]
            self.rows += page
            if page:
                self.seq = page[-1]["seq"]
            if len(page) < 500:
                break
        self.rows = [r for r in self.rows if r["ts"] > time.time() - 80 * 3600]

    def shop(self, d):
        return self.u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))

    def ours(self, kind, t0, t1=None):
        t1 = t1 or time.time() + 1e9
        return [r["data"] for r in self.rows if r["kind"] == kind and t0 <= r["ts"] - SKEW < t1 and self.shop(r["data"]) == ME]


def read_tail(path, size=3_000_000):
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - size))
        return f.read().decode("utf-8", "replace").splitlines()


def shop_ops():
    for line in reversed(read_tail(os.path.join(R4, "logs/react.jsonl"))):
        if '"action": "shop_ops_read"' in line:
            m = re.search(r'\\"balance\\": (\d+), \\"stock_units\\": (\d+), \\"stock_value_at_cost\\": (\d+)', line)
            if m:
                return {"balance": int(m[1]), "stock_units": int(m[2]), "stock_value": int(m[3])}
    return {}


def restart(st, why, stop_first):
    """The only action this program takes on the agent: run.sh (stop and) start, one tunnel (NO_APP_TUNNEL=1)."""
    st["last_restart"] = time.time()
    if stop_first:
        subprocess.run(["./run.sh", "stop"], cwd=R4, capture_output=True, text=True, timeout=60)
    r = subprocess.run(["./run.sh", "start"], cwd=R4, capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, NO_APP_TUNNEL="1"))
    alert(f"{why}; restarted the agent with NO_APP_TUNNEL=1 ({(r.stdout.splitlines() or ['?'])[-1][:80]})", st, f"restart-{round(time.time())}")
    st["restarts"].append(time.time())


def health(st):
    out = subprocess.run(["./run.sh", "status"], cwd=R4, capture_output=True, text=True).stdout.splitlines()
    running = bool(out) and out[0].startswith("running")
    age = time.time() - os.path.getmtime(os.path.join(R4, "logs/agent-kit.log"))
    clock = time.strftime("%H:%M:%S", time.localtime(time.time() - 900))
    fails = sum(1 for l in read_tail(os.path.join(R4, "logs/agent-kit.log"), 200_000)[-400:]
                if "model call failed" in l and l[:8] >= clock)
    st["misses"] = 0 if running else st["misses"] + 1
    if st["misses"] >= 2 and time.time() - st["last_restart"] > 600:
        restart(st, "agent supervisor was not running", stop_first=False)
    if running and age > 900:
        alert(f"agent-kit.log not written for {age / 60:.0f} min", st, "log-age")
    if running and age > 1200 and time.time() - st["last_restart"] > 1800:
        restart(st, f"agent-kit.log silent for {age / 60:.0f} min (kit hung or restart loop)", stop_first=True)
    if fails >= 10:
        alert(f"{fails} model call failures in 15 min", st, "model-fail")
    return {"running": running, "log_age_s": round(age), "model_fails_15m": fails}


def snapshot(st, led):
    now = time.time()
    shops = {s["name"]: s for s in get("/api/shops")["shops"]}
    board = {s["name"]: s.get("rank") for s in get("/api/board")["shops"]}
    st["pubkeys"] = {n: shops[n]["pubkey"] for n in WATCH if n in shops}
    wallets = {}
    for n in WATCH:
        try:
            wallets[n] = round(balance(shops[n]["pubkey"]))
        except Exception:
            pass
    url = (shops.get(ME) or {}).get("url")
    try:
        ok = bool(url) and urllib.request.urlopen(urllib.request.Request(url.rstrip("/") + "/.well-known/agent-card.json",
                                                                           headers=UA), timeout=15).status == 200
    except Exception:
        ok = False
    st["card_misses"] = 0 if ok else st.get("card_misses", 0) + 1
    if st["card_misses"] >= 2:
        alert("our shop is not listed or its agent card does not answer (2 snapshots in a row)", st, "card")
        if time.time() - st["last_restart"] > 1800:
            restart(st, "shop unreachable from the market", stop_first=True)
            st["card_misses"] = 0
    led.update()
    t0 = st.get("last_snap_ts") or now - 600
    sells = led.ours("settle", t0)
    buys = led.ours("supply", t0)
    snap = {"ts": round(now), "wallet": wallets, "board": {n: board.get(n) for n in WATCH},
            "board_top": sorted(((r, n) for n, r in board.items() if r), key=lambda x: x[0])[:8],
            "stock_units": sum(shops.get(ME, {}).get("stock", {}).values()),
            "rice_shelf": shops.get(ME, {}).get("stock", {}).get(RICE, 0), "ops": shop_ops(),
            "sales": len(sells), "buys": sum(d.get("qty", 1) for d in buys), "buy_cost": sum(d.get("total", 0) for d in buys),
            "rice_bought": sum(d.get("qty", 1) for d in buys if d.get("sku") == RICE),
            "expired": sum(len(d.get("units", [])) for d in led.ours("expire", t0))}
    with open(os.path.join(OUT, "snapshots.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(snap, ensure_ascii=False) + "\n")
    st["last_snap_ts"] = now
    # alert rules
    snaps = load_snaps(now - 7200)
    mine = [(s["ts"], s["wallet"].get(ME)) for s in snaps if s["wallet"].get(ME)]
    if mine and max(w for _, w in mine) - mine[-1][1] >= 300_000:
        alert(f"wallet {mine[-1][1]:,} down {max(w for _, w in mine) - mine[-1][1]:,} from its 2 h high", st, "wallet-drop")
    if len(snaps) >= 3 and all(s["rice_shelf"] == 0 for s in snaps[-3:]):
        alert("rice shelf empty for 30+ min", st, "rice-empty")
    if len(snaps) >= 9 and sum(s["sales"] for s in snaps[-9:]) == 0:
        alert("no sale on the ledger for 90 min", st, "no-sale")
    if snap["expired"]:
        alert(f"{snap['expired']} of our units expired since the last snapshot", st, f"expired-{round(now)}")
    for line in read_tail(os.path.join(R4, "logs/react.jsonl"), 1_500_000):
        if '"action": "window_buyer"' in line and '\\"errors\\"' in line:
            m = re.search(r'"ts": (\d+)', line)
            if m and int(m[1]) > t0:
                alert("window_buyer reported errors at " + hm(int(m[1])), st, f"buyer-{m[1]}")
    log(f"snapshot wallet {wallets.get(ME)} rice {snap['rice_shelf']} sales {snap['sales']} buys {snap['buys']}")
    return snap


def load_snaps(since):
    p = os.path.join(OUT, "snapshots.jsonl")
    if not os.path.exists(p):
        return []
    out = []
    for line in open(p, encoding="utf-8"):
        try:
            s = json.loads(line)
        except ValueError:
            continue
        if s["ts"] >= since:
            out.append(s)
    return out


def at(snaps, t):
    return min(snaps, key=lambda s: abs(s["ts"] - t)) if snaps else None


def digest(st, led, hl):
    """Facts only, as plain text lines; every number Haiku may use is here."""
    now = time.time()
    mid = datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()
    snaps = load_snaps(now - 26 * 3600)
    cur, h1, m0 = snaps[-1], at(snaps, now - 3600), at(snaps, mid)
    if not h1 or abs(h1["ts"] - (now - 3600)) > 900:
        h1 = wallets_at(now - 3600, st["pubkeys"])
    if not m0 or abs(m0["ts"] - mid) > 900:
        m0 = wallets_at(mid, st["pubkeys"])
    w = lambda s, n: (s or {}).get("wallet", {}).get(n)
    ops = cur.get("ops", {})
    L = [f"시각 {time.strftime('%m-%d %H:%M')}"]
    me, me1, me0 = w(cur, ME), w(h1, ME), w(m0, ME)
    L.append(f"우리 지갑 {me:,}원, 1시간 전 {me1:,}원(변화 {me - me1:+,}), 자정 {me0:,}원(변화 {me - me0:+,})")
    if ops:
        L.append(f"재고 {ops['stock_units']}개, 원가 {ops['stock_value']:,}원, 지갑+재고 {me + ops['stock_value']:,}원")
    sells = led.ours("settle", now - 3600)
    sells_d = led.ours("settle", mid)
    buys = led.ours("supply", now - 3600)
    L.append(f"판매(장부, 가린 판매 포함) 최근 1시간 {len(sells)}건, 자정 이후 {len(sells_d)}건")
    by = collections.Counter()
    for d in buys:
        by[d.get("sku")] += d.get("qty", 1)
    plan = json.load(open(os.path.join(R4, "plan.json"), encoding="utf-8"))
    name = lambda s: (plan.get(s, {}) or {}).get("short", s) if isinstance(plan.get(s), dict) else s
    L.append(f"매입 최근 1시간 {sum(by.values())}개 {sum(d.get('total', 0) for d in buys):,}원: "
             + (", ".join(f"{name(s)} {q}" for s, q in by.most_common()) or "없음"))
    shelf = [s["rice_shelf"] for s in snaps if s["ts"] >= now - 3600]
    L.append(f"쌀 재고 지금 {cur['rice_shelf']}개, 최근 1시간 최소 {min(shelf) if shelf else '-'} 최대 {max(shelf) if shelf else '-'}"
             f", 쌀 매입 최근 1시간 {sum(s['rice_bought'] for s in snaps if s['ts'] >= now - 3600)}개")
    items = collections.Counter()
    left = 0
    last = 0
    for line in open(os.path.join(R4, "logs/sales.jsonl"), encoding="utf-8"):
        try:
            x = json.loads(line)
        except ValueError:
            continue
        last = max(last, x["ts"] - SKEW)
        if x["ts"] - SKEW >= mid:
            items[x["name"][:12]] += 1
            left += x.get("cash_left", 0)
    L.append(f"품목별 판매 자정 이후(판매 기록 파일, {hm(last)}까지 기록): " + (", ".join(f"{k} {v}" for k, v in items.most_common(8)) or "없음")
             + f"; 남긴 돈 합계 {round(left):,}원")
    L.append("경쟁 가게 지갑(지금 / 1시간 변화 / 자정 이후 변화 / 게시판):")
    for n in WATCH:
        if w(cur, n) is None:
            continue
        L.append(f"- {n}: {w(cur, n):,} / {w(cur, n) - (w(h1, n) or w(cur, n)):+,} / {w(cur, n) - (w(m0, n) or w(cur, n)):+,} / {cur['board'].get(n)}")
    L.append("게시판 상위: " + ", ".join(f"{r}위 {n}" for r, n in cur["board_top"]))
    yeon = w(cur, "yeonsong2")
    if yeon:
        L.append(f"yeonsong2와 지갑 차이 {yeon - me:,}원")
    hours = (GOAL_AT - now) / 3600
    if hours > 0:
        L.append(f"목표 1,000만(12-08 19:00)까지 {GOAL - me:,}원, 남은 {hours:.1f}시간, 시간당 필요 {round((GOAL - me) / hours):,}원")
    L.append(f"에이전트 실행 {'중' if hl['running'] else '아님'}, 로그 갱신 {hl['log_age_s']}초 전, 15분 모델 실패 {hl['model_fails_15m']}번, "
             f"하네스 재시작 횟수 {len(st['restarts'])}")
    al = []
    p = os.path.join(OUT, "alerts.log")
    if os.path.exists(p):
        al = [l.strip() for l in open(p, encoding="utf-8") if l[:11] >= time.strftime("%m-%d %H:%M", time.localtime(now - 3600))]
    L.append("최근 1시간 알림: " + (" | ".join(al) if al else "없음"))
    return "\n".join(L)


def nums(text):
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]{2,}", text)}


def haiku(text):
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDECODE") and k != "CLAUDE_CODE_ENTRYPOINT"}
    env.setdefault("CLAUDE_CONFIG_DIR", os.path.expanduser("~/.claude-jiseok"))
    try:
        r = subprocess.run(HAIKU + ["--system-prompt", HAIKU_SYSTEM], input=text, capture_output=True, text=True,
                           timeout=150, cwd=tempfile.gettempdir(), env=env)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    if r.returncode != 0 or not r.stdout.strip():
        return None, f"exit {r.returncode}: {r.stderr.strip()[-200:]}"
    extra = nums(r.stdout) - nums(text)
    if len(extra) > 2:
        return None, f"numbers not in the digest: {sorted(extra)[:6]}"
    return r.stdout.strip(), "ok"


def report(st, led, hl, tag=None):
    d = digest(st, led, hl)
    body, why = haiku(d)
    stamp = tag or time.strftime("%m%d-%H")
    head = f"<!-- written {time.strftime('%m-%d %H:%M')} by harness/meta_harness.py; Haiku: {why} -->\n"
    text = head + (body if body else "# 마을곳간 보고서 (Haiku 없이 원본 숫자)\n") + "\n\n## 원본 숫자 (코드가 만든 요약)\n```\n" + d + "\n```\n"
    try:
        text += "\n" + open(os.path.join(OUT, "tool_audit.md"), encoding="utf-8").read()
    except OSError:
        pass
    os.makedirs(os.path.join(OUT, "reports"), exist_ok=True)
    for p in (os.path.join(OUT, "reports", f"report-{stamp}.md"), os.path.join(OUT, "latest.md")):
        open(p, "w", encoding="utf-8").write(text)
    log(f"report {stamp} written (Haiku {why})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", default="2026-12-09 00:00")
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    until = time.mktime(time.strptime(a.until, "%Y-%m-%d %H:%M"))
    os.makedirs(OUT, exist_ok=True)
    sp = os.path.join(OUT, "state.json")
    try:
        st = json.load(open(sp))
    except (OSError, ValueError):
        st = {}
    for k, v in (("alerted", {}), ("misses", 0), ("last_restart", 0), ("restarts", []), ("reported", "")):
        st.setdefault(k, v)
    led = Ledger()
    log(f"start; ledger seq {led.seq}, {len(led.rows)} rows in memory, until {a.until}")
    last_snap = last_feed = 0
    while True:
        try:
            hl = health(st)
            if time.time() - last_snap >= 600 or a.once:
                snapshot(st, led)
                try:
                    importlib.reload(tool_audit).main(quiet=True)   # edits to the audit apply without a restart
                except Exception as e:                  # the audit must never stop the health checks
                    log("tool audit error:", type(e).__name__, str(e)[:200])
                last_snap = time.time()
            if time.time() - last_feed >= 120:          # the mini app's market, journal, shelf and tools tabs
                try:
                    importlib.reload(app_feed).main(ledger=led)   # its in-memory public ledger (80 h) for the market insights
                except Exception as e:
                    log("app feed error:", type(e).__name__, str(e)[:200])
                last_feed = time.time()
            hour = time.strftime("%m%d-%H")
            if a.once or (time.localtime().tm_min >= 5 and st["reported"] != hour):
                report(st, led, hl)
                st["reported"] = hour
            if time.time() >= until:
                report(st, led, hl, "final-" + time.strftime("%m%d-%H%M"))
                json.dump(st, open(sp, "w"))
                log("until reached; stopping")
                return
        except Exception as e:
            log("error:", type(e).__name__, str(e)[:300])
        json.dump(st, open(sp, "w"))
        if a.once:
            return
        time.sleep(60)


if __name__ == "__main__":
    main()
