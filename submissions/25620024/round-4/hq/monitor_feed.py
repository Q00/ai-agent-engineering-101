#!/usr/bin/env python3
"""모니터 피드 (code only, no model): app/monitor.json for app/monitor.html, and the owner's run buttons.

    python monitor_feed.py --dir <round-4 dir> [--app http://127.0.0.1:8800] [--dry]

Runs every 5 minutes (next to lifeline). Reads only files the shop already keeps, plus three public reads
(/api/shops for our wallet address, /api/chain for the credit scale, the Maroo RPC for the wallet balance).

Run buttons: the page sends a chat line through miniapp.chat. "[진단 실행]" from the owner starts hq/consult.py
here (at most once in 30 minutes; the owner's Codex plan pays for it). "[운영 실행]" needs nothing here: the
chat line itself wakes the branch manager. hq/monitor_state.json remembers the last handled button.
"""
import argparse, json, re, subprocess, sys, time, urllib.request
from collections import Counter, defaultdict
from pathlib import Path

MARKET = "https://market.ourolabs.ai"
RPC = "https://rpc-testnet.maroo.io"
SHOP = "아마-ZONE"
DIAG_GAP = 1800


def kst(ts, fmt):
    return time.strftime(fmt, time.gmtime(ts + 9 * 3600))   # the VPS clock is UTC


def rd(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def jl(p, last=None):
    try:
        lines = Path(p).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for l in lines[-last:] if last else lines:
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out


def get(url, body=None, timeout=10, cookie=None):
    h = {"content-type": "application/json", "user-agent": "shop-monitor/1.0"}
    if cookie:
        h["cookie"] = cookie
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers=h)   # the RPC refuses Python's default agent
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wallet():
    """Our shop wallet in credits, or None when a read fails (the page then shows '확인 불가')."""
    try:
        addr = next(s["pubkey"] for s in get(f"{MARKET}/api/shops")["shops"] if s["name"] == SHOP)
        wei = int(get(RPC, {"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [addr, "latest"]})["result"], 16)
        return round(wei / int(get(f"{MARKET}/api/chain")["credit_wei"]))
    except Exception:
        return None


def money(events, now, hours):
    m = {"sale": 0, "supply": 0, "expire": 0}
    for ts, kind, amount in events:
        if now - ts < hours * 3600 and kind in m:
            m[kind] += amount
    return {"in": round(m["sale"]), "out": round(m["supply"]), "lost": round(m["expire"]),
            "net": round(m["sale"] - m["supply"])}


def popular(sales, now):
    day, ever = Counter(), Counter()
    rev_day, rev_ever = defaultdict(int), defaultdict(int)
    for s in sales:
        ever[s["name"]] += 1
        rev_ever[s["name"]] += s.get("amount", 0)
        if now - s["ts"] < 86400:
            day[s["name"]] += 1
            rev_day[s["name"]] += s.get("amount", 0)
    top = lambda c, rev: [{"name": n, "n": k, "revenue": rev[n]} for n, k in c.most_common(5)]
    return top(day, rev_day), top(ever, rev_ever)


def rising(radar):
    """Families customers talk about more in the last 3 hours than in the 3 before (forum, all shops)."""
    rows = [{"family": f["family"], "now": f.get("last_3h", 0), "before": f.get("prev_3h", 0)}
            for f in (radar or {}).get("families") or []]
    rows = [r for r in rows if r["now"] > r["before"]]
    return sorted(rows, key=lambda r: (r["now"] - r["before"], r["now"]), reverse=True)[:5]


FUNNEL_KEYS = [("f_visits", "방문", 0), ("f_buy_rate", "우리 구매", 1), ("f_rival_rate", "다른 가게", 1),
               ("f_none_rate", "구매 없음", 1), ("f_missing_rate", "품목 없음·품절", 1), ("f_quote_drop", "견적 후 이탈", 1)]


def funnel_change(rows):
    """One line: what moved between the last two hourly funnel rows (hq/funnel.jsonl, written by hq/funnel.py)."""
    if len(rows) < 2:
        return None
    a, b = (r.get("metrics") or {} for r in rows[-2:])
    parts = []
    for k, label, rate in FUNNEL_KEYS:
        x, y = a.get(k), b.get(k)
        if x is None or y is None or x == y:
            continue
        parts.append(f"{label} {x * 100:.1f}→{y * 100:.1f}%" if rate else f"{label} {x}→{y}")
    top = lambda r: ((r.get("leaks") or [{}])[0]).get("leak")
    if top(rows[-2]) != top(rows[-1]):
        parts.append(f"가장 큰 새는 곳 {top(rows[-2])}→{top(rows[-1])}")
    return f"{rows[-2].get('at')} → {rows[-1].get('at')}: " + (", ".join(parts) if parts else "달라진 숫자 없음")


def diag_gate(now, diag_at, by):
    """-> (run, note). 12-03 (owner '내가 진단을 누르면 예외적으로 실행해'): the owner's press runs at once; anything else keeps
    the 30 minutes."""
    if by == "owner" or now - diag_at >= DIAG_GAP: return True, ""
    return False, f"진단은 30분에 한 번: {kst(diag_at, '%H:%M')}에 이미 실행"


_T15 = 1796249700                                          # 12-03 07:15 KST
assert diag_gate(_T15 + 300, _T15, "owner") == (True, "")   # 07:15 ran, the owner presses at 07:20: it runs
assert diag_gate(_T15 + 300, _T15, "auto")[0] is False      # 07:20, not the owner: the 30 minutes hold


def buttons(root, app, now, dry):
    """Handle the owner's run buttons seen in the app chat since the last look."""
    first = not (root / "hq/monitor_state.json").exists()
    st = rd(root / "hq/monitor_state.json", {"seen": 0, "diag_at": 0, "ops_at": 0})
    try:   # the mini app sits behind the access code: same cookie as hq/consult.py and hq/supply_bell.py
        key = (root / ".kit" / "app.key").read_text(encoding="utf-8").strip()
        chat = get(f"{app}/api/state", timeout=5, cookie=f"miniapp_access={key}").get("chat") or []
    except Exception:
        return st
    if first:   # never replay button presses from before the feed existed
        st["seen"] = max([m.get("ts", 0) for m in chat] + [0])
    for m in chat:
        if m.get("ts", 0) <= st["seen"] or m.get("who") != "사장님":
            continue
        st["seen"] = m["ts"]
        text = str(m.get("text", ""))
        if text.startswith("[운영 실행]"):
            st["ops_at"] = m["ts"]
        elif text.startswith("[진단 실행]"):
            ok, note = diag_gate(now, st["diag_at"], "owner")   # a chat line from 사장님 is the owner's own press (the page's access code)
            if not ok:
                st["diag_note"] = note
                continue
            st["diag_at"], st["diag_note"] = now, "진단 요청 접수: 본사가 6분 안에 시작"
            if not dry:
                # 12-03: this feed runs as market, which cannot run codex under /root; root's 5-minute hq/consult_runner.py takes the request
                (root / "hq/consult_request.json").write_text(json.dumps({"by": "owner", "at": int(now)}), encoding="utf-8")
    if not dry:
        (root / "hq/monitor_state.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return st


CONSULT_SAYS = [("Permission denied", "진단 실패: 본사 진단 프로그램을 실행할 권한이 없음(운영 확인 필요)"),
                ("12 diagnoses", "진단 건너뜀: 본사 진단 한도(24시간 12회·6시간 2회)에 걸림"),
                ("no sale on the whole market", "진단 건너뜀: 최근 1시간 시장 전체 판매 없음"),
                ("kept, not sent", "진단 끝: 결과 보관(지점장에게는 안 보냄)"),
                ("[consult] sent", "진단 끝: 지점장에게 보냄"), ("branch manager:", "진단 끝: 지점장에게 보냄")]


OVER_CAP = "상한(12) 초과"   # consult.py --owner: the owner's press past 12 a day runs anyway and logs this warning first


def line_note(line):
    for key, note in CONSULT_SAYS:
        if key in line:
            return note
    if re.match(r"\w+(Error|Exception)\b", line):   # the last line of a traceback
        return "진단 실패: 오류로 멈춤(운영 확인 필요)"
    return None


def diag_result(root, st):
    """consult.py may skip on its own caps after the button started it: show what it last said, not just '시작'."""
    log = root / "hq/consult_button.log"
    try:
        if log.stat().st_mtime < int(st.get("diag_at") or 0):   # nothing written since this press yet
            return st.get("diag_note")
        lines = log.read_text(encoding="utf-8").strip().splitlines()[-20:]
    except OSError:
        return st.get("diag_note")
    for i in range(len(lines) - 1, -1, -1):
        note = line_note(lines[i])
        if note:   # this run's over-cap warning sits between the previous run's result and this one
            j = i - 1
            while j >= 0 and not line_note(lines[j]):
                if OVER_CAP in lines[j]:
                    return note + " · 오늘 12회 상한을 넘긴 사장님 실행"
                j -= 1
            return note
        if OVER_CAP in lines[i]:
            return "진단 실행 중 · 오늘 12회 상한을 넘긴 사장님 실행"
    return st.get("diag_note")


def buy_hold(root):
    """hq/buy_hold.json exists only while HQ's purchase reconciliation is off; the page shows it as a red line."""
    h = rd(root / "hq/buy_hold.json")
    if not isinstance(h, dict):
        return None if not (root / "hq/buy_hold.json").exists() else {"why": "매입 멈춤 파일을 읽지 못함", "ts": None}
    return {"why": str(h.get("why") or "이유 없음")[:200], "ts": h.get("ts")}


BUSY = "(the agent is busy; ask again)"
APQ = re.compile(r"^\[승인 요청 #([\w-]+)\]\s*([\s\S]*)$")
APA = re.compile(r"^\[승인 답\] #([\w-]+) ")


def approvals(chat, now, days=7):  # 3일이면 12-09 요청이 라운드 중에 사라짐(12-12 강정숙 건)
    """Open owner approvals in the whole chat: an agent "[승인 요청 #id]" with no answer the agent took (an answer followed by
    the kit's busy line was dropped by the kit, so it does not count). Newest first, at most 10, last `days` days."""
    answered = {}
    for i, m in enumerate(chat):
        a = m.get("who") not in ("agent", "kit") and APA.match(str(m.get("text", "")))
        if a and (chat[i + 1] if i + 1 < len(chat) else {}).get("text") != BUSY:
            answered[a.group(1)] = i
    out = {}
    for i, m in enumerate(chat):
        r = m.get("who") == "agent" and APQ.match(str(m.get("text", "")))
        # 답 뒤에 지점장이 같은 #id로 다시 묻는 경우(예: 원 거래 해시 요청)는 새 질문이므로 열린 것으로 본다
        if r and answered.get(r.group(1), -1) < i and now - m.get("ts", 0) < days * 86400:
            out[r.group(1)] = {"id": r.group(1), "text": r.group(2)[:600], "at": kst(m.get("ts", 0), "%m-%d %H:%M"), "ts": m.get("ts", 0)}
    return sorted(out.values(), key=lambda x: -x["ts"])[:10]


def build(root, app="http://127.0.0.1:8800", dry=False, now=None):
    now = now or time.time()
    live, status, metrics = rd(root / "app/live.json", {}), rd(root / "app/status.json", {}), rd(root / "app/metrics.json", {})
    sales = (rd(root / "data/settle_state.json", {}) or {}).get("sales") or []
    events = (rd(root / "hq/cash_state.json", {}) or {}).get("events") or []
    day, ever = popular(sales, now)
    hourly = [0] * 12
    for s in sales:
        h = int((now - s["ts"]) // 3600)
        if 0 <= h < 12:
            hourly[11 - h] += 1
    stock = live.get("stock") or []
    st = buttons(root, app, now, dry)
    consult = rd(root / "app/consult.json", {}) or {}
    return {
        "updated": kst(now, "%m-%d %H:%M"),
        "rank": status.get("rank"),
        "safe_mode": (root / "hq/safe_mode.json").exists(),
        "buy_hold": buy_hold(root),
        "stock": {"units": sum(x.get("count", 1) for x in stock), "skus": len({x["name"] for x in stock}), "rows": stock},
        "funds": {"wallet": None if dry else wallet(), "h6": money(events, now, 6), "h24": money(events, now, 24)},
        "sales": {"total": status.get("sales"), "revenue": status.get("revenue"), "customers": live.get("customers"),
                  "repeat": live.get("repeat_customers"), "h1": metrics.get("h1", {}), "h6": metrics.get("h6", {}),
                  "hourly": hourly, "last": (live.get("last_sales") or [])[:6]},
        "funnel_change": funnel_change(jl(root / "hq/funnel.jsonl", 2)),
        "popular": {"today": day, "all_time": ever, "rising": rising(rd(root / "hq/demand_radar.json"))},
        "incidents": [{"at": i.get("at"), "kind": i.get("kind"), "result": i.get("result")}
                      for i in jl(root / "hq/incidents.jsonl", 5)][::-1],
        "diagnosis": {"at": consult.get("at"), "summary": str((consult.get("answer") or {}).get("summary") or consult.get("summary") or "")[:400]},
        "approvals": [x for x in approvals(jl(root / ".kit/chat.jsonl"), now)
                      if x["id"] not in set((rd(root / "app-data/ap_closed.json", {}) or {}).get("ids") or [])],   # 사장님이 "이미 처리됨"으로 닫은 것
        "runs": {"diag_at": st.get("diag_at"), "ops_at": st.get("ops_at"), "diag_note": diag_result(root, st)},
    }


def selftest():
    now = 1_800_000_000
    ev = [[now - 100, "sale", 5000], [now - 200, "supply", 3000], [now - 90000, "sale", 999]]
    assert money(ev, now, 6) == {"in": 5000, "out": 3000, "lost": 0, "net": 2000}
    s = [{"ts": now - 10, "name": "계란", "amount": 7000}, {"ts": now - 20, "name": "계란", "amount": 7000},
         {"ts": now - 90000, "name": "김치", "amount": 9000}]
    day, ever = popular(s, now)
    assert day[0] == {"name": "계란", "n": 2, "revenue": 14000} and len(day) == 1 and len(ever) == 2
    s.append({"ts": now - 90000, "name": "계란", "amount": 5000})
    assert popular(s, now)[0][0]["revenue"] == 14000 and popular(s, now)[1][0]["revenue"] == 19000   # today counts today only
    assert rising({"families": [{"family": "쌀", "last_3h": 5, "prev_3h": 1}, {"family": "두부", "last_3h": 1, "prev_3h": 3}]}) \
        == [{"family": "쌀", "now": 5, "before": 1}]
    r1 = {"at": "14:40", "metrics": {"f_visits": 168, "f_buy_rate": 0.375, "f_rival_rate": 0.268}, "leaks": [{"leak": "품목 없음"}]}
    r2 = {"at": "15:40", "metrics": {"f_visits": 163, "f_buy_rate": 0.38, "f_rival_rate": 0.268}, "leaks": [{"leak": "견적 후 이탈"}]}
    assert funnel_change([r1, r2]) == "14:40 → 15:40: 방문 168→163, 우리 구매 37.5→38.0%, 가장 큰 새는 곳 품목 없음→견적 후 이탈"
    assert funnel_change([r1]) is None and funnel_change([r1, r1]).endswith("달라진 숫자 없음")
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        r = Path(d); (r / "hq").mkdir()
        st = {"diag_at": time.time() - 5, "diag_note": "본사 진단 시작"}
        assert diag_result(r, st) == "본사 진단 시작"   # no log yet
        (r / "hq/consult_button.log").write_text("[consult] 12 diagnoses in 24 hours and 2 in the last 6 already: skipped\n")
        assert diag_result(r, st).startswith("진단 건너뜀: 본사 진단 한도")
        assert buy_hold(r) is None
        (r / "hq/buy_hold.json").write_text('{"ts": 1, "why": "매입 대사 불일치: x", "detail": {}}', encoding="utf-8")
        assert buy_hold(r) == {"why": "매입 대사 불일치: x", "ts": 1}
        log = r / "hq/consult_button.log"
        log.write_text("[consult] sent\n[consult] 사장님 버튼: 오늘 13번째, 상한(12) 초과\n")
        assert diag_result(r, st) == "진단 실행 중 · 오늘 12회 상한을 넘긴 사장님 실행"
        log.write_text(log.read_text() + "[consult] sent\n")
        assert diag_result(r, st) == "진단 끝: 지점장에게 보냄 · 오늘 12회 상한을 넘긴 사장님 실행"
        log.write_text(log.read_text() + "Traceback (most recent call last):\n  File x\nPermissionError: [Errno 13] Permission denied: 'codex'\n")
        assert diag_result(r, st).startswith("진단 실패: 본사 진단 프로그램을 실행할 권한")   # the earlier warning was the previous run's
        log.write_text("Traceback (most recent call last):\nValueError: x\n")
        assert diag_result(r, st) == "진단 실패: 오류로 멈춤(운영 확인 필요)"
        st["diag_at"] = time.time() + 60   # a newer press the log has not answered yet
        assert diag_result(r, st) == "본사 진단 시작"
    c = [{"who": "agent", "text": "[승인 요청 #a] 환불?", "ts": now - 50}, {"who": "agent", "text": "[승인 요청 #b] 매입?", "ts": now - 40},
         {"who": "사장님", "text": "[승인 답] #a 승인", "ts": now - 30}, {"who": "agent", "text": "ok", "ts": now - 29},
         {"who": "사장님", "text": "[승인 답] #b 승인", "ts": now - 20}, {"who": "agent", "text": BUSY, "ts": now - 19},
         {"who": "agent", "text": "[승인 요청 #old] x", "ts": now - 9 * 86400}]
    c += [{"who": "사장님", "text": "[승인 답] #c 승인", "ts": now - 50}, {"who": "agent", "text": "ok", "ts": now - 49},
          {"who": "agent", "text": "[승인 요청 #c] 원 거래 해시를 알려 주세요", "ts": now - 48},
          {"who": "agent", "text": "[승인 요청 #환불-d-1] x", "ts": now - 47}, {"who": "사장님", "text": "[승인 답] #환불-d-1 승인", "ts": now - 46},
          {"who": "agent", "text": "ok", "ts": now - 45}]
    assert sorted(x["id"] for x in approvals(c, now)) == ["b", "c"]  # c re-asked after its answer; 한글 id d answered   # a answered; b's answer was dropped (busy); old is past 7 days
    print("selftest ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir")
    ap.add_argument("--app", default="http://127.0.0.1:8800")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        sys.exit()
    root = Path(a.dir)
    out = build(root, a.app, a.dry)
    if a.dry:
        print(json.dumps(out, ensure_ascii=False, indent=1)[:3000])
    else:
        tmp = root / "app/monitor.json.tmp"
        tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        tmp.replace(root / "app/monitor.json")
