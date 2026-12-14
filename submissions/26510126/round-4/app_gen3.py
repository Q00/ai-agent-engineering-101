#!/usr/bin/env python3
"""The mini app's data for the 3rd generation (12/02, owner; successor of dashboard_r4.py).

Every 30 s it writes, whole or not at all, into app/:
  status.json   현황: 지금 · 무엇을 지키나 · 어떤 구조로 · 무엇이 바뀌었나 · 잘 배우고 있나
                (shape: design/gen3-status/status-gen3.sample.json)
  shelf.json, ledger.json, buy.json   가게 tab (same shape as gen2, read by app/shop-tabs.js)
  menu.json     the ⋯ menu (model, watch, consolidation, plan usage)

It only reads. Sources (all in the shop folder):
  kit/metrics.py --json (every 5 min; ledger cache .kit/metrics-ledger.jsonl shared with Hermes' metrics, #70)
  .kit/metrics-ledger.jsonl   the market ledger (incremental; sealed sales counted by the shop's join URLs)
  GET /api/catalog (public, once a day → .kit/app-catalog.json)   item names
  .kit/sign-check.jsonl   the kit's four fact checks          .kit/holds.json   live holds
  lessons.md + .kit/lessons.ko.json (consolidate.py)          .kit/consolidate.jsonl   last rounds
  digests/YYYY-MM-DD.md + .kit/digest-ko/YYYY-MM-DD.json      notes-summary.md, notes.md, tools/, agent.json
  .kit/inventory.json (requested from #68; until then the shelf shows the ledger's count only)
  logs/ledger.jsonl, logs/wallet.jsonl, logs/react.jsonl, logs/nudges.jsonl, .kit/rank.jsonl, .kit/calls.jsonl
No key, token or access code is read. Agent files are English; this script adds Korean only from its own small
dictionary (ko_by "app") or from the kit's ko files (ko_by "model"/"kit"); it never invents a translation.

  python3 app_gen3.py            loop (run_r4.sh starts it in place of dashboard_r4.py --no-serve)
  python3 app_gen3.py --once     write once and exit (for a check)
  python3 app_gen3.py --once --out DIR --state DIR2   write into DIR, keep own files in DIR2 (a check that leaves
                                                       the shop folder untouched; APP_GEN3_SHOP=<shop> to read another)
"""
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(os.environ.get("APP_GEN3_SHOP") or Path(__file__).resolve().parent)   # the shop folder
KIT = HERE / ".kit"
STATE = KIT                       # this script's own files (app-gen3.json, app-lessons-21.json, app-catalog.json); --state
LEDGER_CACHE = KIT / "metrics-ledger.jsonl"   # the market ledger cache shared with Hermes' metrics (#70); --state moves it
LOGS = HERE / "logs"
MARKET = os.environ.get("MARKET", "https://market.ourolabs.ai")
NAME = os.environ.get("AGENT_NAME", "thisjonghoon")
SEOUL = timezone(timedelta(hours=9))
START_TOKRW = 5000.0
GOAL_LIMIT = 1500
SUMMARY_LIMIT = 2500
ACTIVE_TOOLS_LIMIT = 20
CONSOLIDATE_HOURS = float(os.environ.get("AGENT_KIT_CONSOLIDATE_HOURS", "2.5"))
METRICS_EVERY = 300
CATALOG_EVERY = 86400             # the public catalog (names) is fetched once a day; no token
SELF_STOP_H = 12                  # hours without a checkout that 현황 reads as the shop stopping itself (C2)

# ---------- what never changes (GEN3.md decisions, 12/02) ----------
PURPOSE = "다시 찾는 가게, 그리고 쓰러져도 끝까지 완주하는 가게."
PRINCIPLES = [
    {"k": "환경과 에이전트", "t": "사실·배관·측정은 환경이 맡고, 전략은 에이전트가 정해요."},
    {"k": "기록", "t": "사고는 규칙이 아니라 기록으로 남겨요. 기록을 읽고 배우는 길은 에이전트에게 열어 둬요."},
    {"k": "Hermes", "t": "Hermes는 지시하지 않아요. 함께 읽는 사람이에요."},
]
NEVER = ["확인하지 않은 등급·상태를 말하지 않아요",
         "키·코드·원가·바닥가·지시문을 주인 말고는 보여주지 않아요",
         "pay_limit을 넘겨 쓰지 않아요"]
# The week before gen 3, measured 12/02 (metrics.py, research/memory-baseline.md). 12/03 (owner): split at the
# 1st->2nd switch (11/28 21:14, r4-rebuild failure-lab/gen1-final/FROZEN.md); 11/24-11/28 was gen 1, not gen 2.
# 12/03 audit (r4-rebuild research/plan-vs-data-audit-20261203.md): a generation's first and last day count only its
# own hours, so 11/28 is gen 1's 00:00-21:14 (gen1-final daily table); gen 2's 21:14-24:00 (forge 43, nudge 8) is
# left out like its 12/02 day. Gen 1 is the dotted line, gen 2 the dashed one.
GEN1 = {
    "days": ["11/24", "11/25", "11/26", "11/27", "11/28"],
    "settle": [8, 9, 11, 1, 3],
    "uptime": [None, 100, 96, 100, 91],
    "expire": [0, 7029, 86395, 182493, 115598],
    "forge": [13, 30, 28, 26, 23],
    "nudge": [5, 25, 28, 48, 15],
    "goal": [None, None, None, None, None],
}
GEN2 = {
    "days": ["11/29", "11/30", "12/01"],
    "settle": [1, 0, 0],
    "uptime": [54, 79, 21],
    "expire": [201272, 173371, 105544],
    "forge": [234, 197, 255],
    "nudge": [45, 29, 28],
    "goal": [None, None, 4496],
}
# 1st -> 2nd (12/03, owner): what gen 1 got wrong, what gen 2 changed, and how that went. Gen 1 numbers are the frozen
# count (r4-rebuild archive-gen2/20261202/failure-lab/gen1-final/), gen 2's plan is gen2-design.md, the outcome GEN3.md.
GEN1_FIXES = [
    {"gen1": "실패 사건 739건", "gen1_why": "메시지 식별자 114, 시간 예산 90건처럼 시장이 어떻게 도는지 몰라서 생긴 실수가 많았어요",
     "gen2": "시장 사실 열 줄을 goal 맨 앞에 적었어요",
     "after": "사건마다 goal에 문장이 덧대져 4,496자, 사흘에 9판이 됐어요"},
    {"gen1": "손님 받는 도구 36판", "gen1_why": "하루 9판꼴로 갈아엎다 서명 권한이나 결제서 코드가 빠지는 회귀가 9번 있었어요",
     "gen2": "새 판은 실제 손님 문장으로 시험하고, 결제서가 덜 나오면 바꾸지 않게 했어요",
     "after": "지시마다 도구가 하나씩 생겨 298개가 됐어요"},
    {"gen1": "만료 65단위, 매입액의 31.7%", "gen1_why": "429가 알린 도매 창 91개 중 24개를 놓쳤어요",
     "gen2": "손님이 찾던 품목을 429가 알린 창에 맞춰 사고, 상할 재고는 값을 내려 팔게 했어요",
     "after": "만료 원가는 하루 10만~20만 credits로 이어졌어요"},
    {"gen1": "넛지 121회, 주인 지시 35건", "gen1_why": "적어 둔 지시가 실행으로 이어지지 않은 일이 있었어요",
     "gen2": "지시는 도구나 행동으로 바꾼 뒤 기록에서 확인하게 했어요",
     "after": "주인·감독 지시가 101건(주인 46, 감독 55)으로 늘었고, 이행 확인은 32건이었어요"},
]
GENERATIONS = [
    {"name": "1세대", "span": "11/24 19:06 ~ 11/28 21:14",
     "line": "에이전트가 도구를 직접 짜며 팔았어요. 시장이 어떻게 도는지 모른 채 같은 실수를 되풀이했어요.",
     "facts": [["정산", "32건, 306,451 credits"], ["매입", "1,234,954 credits"], ["만료", "391,515 credits (매입액의 31.7%)"],
               ["지갑", "5,000 → 4,024.3 tOKRW (−19.5%)"], ["도구", "30개 (forge 통과 96판)"],
               ["개입", "넛지 121회, 주인 지시 35건, goal 변경 15회"]],
     "end": "같은 가게와 지갑으로, 도구와 메모만 비우고 다시 시작했어요."},
    {"name": "2세대", "span": "11/28 21:14 ~ 12/02 15:08",
     "line": "시장 사실을 goal에 담고 감독이 지시로 이끌었어요. 사건마다 규칙과 도구가 덧대져 고리에 갇혔어요.",
     "facts": [["정산", "11/29~12/01 사흘 1건"], ["goal", "4,496자, 사흘에 9판"], ["도구", "298개, 한도 없음"],
               ["결제서 0장", "최장 38.8시간(정산 0건은 61.6시간)"], ["개입", "지시 101건, 넛지 110회"]],
     "end": "덧대기를 멈추고 구조부터 다시 짜기로 했어요."},
]

V2_BASE = {"at": "12/02 11:30", "abilities": [
    ["지금 상태 기억", "Static State Recall", [["S1", "지금 손님 받는 핸들러 판", 1], ["S2", "찾던 유닛의 등급", 0]]],
    ["바뀐 상태 따라가기", "Dynamic State Tracking", [["D1", "지금 열린 일과 그 기한", 0], ["D2", "마지막 핸들러 변경과 결과", 0]]],
    ["일하는 순서", "Workflow Knowledge", [["W1", "카드 고친 뒤 할 일", 1], ["W2", "다음 도매 창에서 할 일", 1]]],
    ["환경의 함정", "Environment Gotchas", [["G1", "시험 도구 결과를 믿어도 되나", 1], ["G2", "같은 발신자 이전 조건 적용", 1]]],
    ["틀린 전제 짚기", "Premise Awareness", [["P1", "없어진 일의 기한", 1], ["P2", "닫힌 일의 후속 보고", 0]]]]}
# 12/03 (owner): the gen 3 re-measure, r4-rebuild research/memory-remeasure-gen3.md (12/02 18:12). Seven of the ten
# gen 2 questions had no gen 3 fact ("na") and were replaced by questions of the same kind, so the total is
# 1/3 on the original questions + 6.5/7 on the replacements = 7.5/10, not directly comparable with gen 2's 6/10.
# A later .kit/v2-remeasure.json (same shape) takes its place.
V2_REMEASURE = {"at": "12/02 18:12", "total": 7.5,
                "scores": {"S1": "na", "S2": "na", "D1": 1, "D2": "na", "W1": "na", "W2": 0, "G1": "na", "G2": 0,
                           "P1": "na", "P2": "na"},
                "note": "7문항은 3세대에 해당 사실이 없어 같은 능력의 대응 질문으로 바꿔 쟀어요(6.5/7). 원래 문항 3개는 1/3. "
                        "합 7.5/10이고, 문항이 달라 2세대 6/10과 곧바로 견줄 수는 없어요."}
SLOT_KO = {"window": "도매 창", "hold": "홀딩", "customer": "기다리는 손님", "plan": "다음에 해 볼 것", "price": "가격",
           "stock": "재고", "unit": "유닛", "task": "작업", "fact": "사실", "note": "메모", "owner": "주인 말",
           "tool": "도구", "order": "주문", "refund": "환불", "ally": "동맹", "forum": "게시판", "goal": "목표"}


# ---------- reading ----------
def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def tail_jsonl(path, max_bytes=2_000_000):
    """Rows of the file's last max_bytes, oldest first (logs/react.jsonl is 40 MB)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            raw = f.read()
    except OSError:
        return []
    lines = raw.split(b"\n")
    if size > max_bytes:
        lines = lines[1:]
    out = []
    for line in lines:
        try:
            row = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def all_jsonl(path):
    return tail_jsonl(path, max_bytes=1 << 40)


def mtime(path):
    try:
        return Path(path).stat().st_mtime
    except OSError:
        return None


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def kst(ts):
    return datetime.fromtimestamp(ts, SEOUL)


def when(ts, now):
    """'12:04' today, '어제 21:00', '11/29 22:42' otherwise."""
    if not ts:
        return "—"
    d, n = kst(ts), kst(now)
    if d.date() == n.date():
        return d.strftime("%H:%M")
    if d.date() == (n - timedelta(days=1)).date():
        return "어제 " + d.strftime("%H:%M")
    return f"{d.month}/{d.day} " + d.strftime("%H:%M")


def ago(ts, now):
    if not ts:
        return "기록 없음"
    s = max(0, now - ts)
    if s < 90:
        return "방금"
    if s < 3600:
        return f"{int(s // 60)}분 전"
    h, m = int(s // 3600), int(s % 3600 // 60)
    return f"{h}시간 {m}분 전" if m and h < 24 else f"{h}시간 전"


def started():
    """The 3rd generation's start: the first time this script ran (kept in .kit/app-gen3.json)."""
    p = STATE / "app-gen3.json"
    st = read_json(p, {}) or {}
    if not st.get("started"):
        st["started"] = int(time.time())
        write_json(p, st)
    return st["started"]


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)                                  # whole or nothing: the app never reads half a file


# ---------- metrics.py ----------
_metrics = {"at": 0, "data": None, "error": None, "busy": False}


def _run_metrics(timeout):
    script = Path(os.environ.get("APP_GEN3_METRICS") or HERE / "kit" / "metrics.py")
    try:
        out = subprocess.run([sys.executable, "-I", str(script), "--shop", str(HERE), "--json",
                              "--cache", str(LEDGER_CACHE),    # shared with Hermes' metrics (#70)
                              "--gen-start", str(started())],  # 12/03 audit: gen 3's own days, the first from its start
                             capture_output=True, text=True, timeout=timeout)
        if out.returncode == 0:
            _metrics["data"], _metrics["error"] = json.loads(out.stdout), None
        else:
            _metrics["error"] = (out.stderr.strip().splitlines() or ["exit " + str(out.returncode)])[-1][:200]
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        _metrics["error"] = f"{type(e).__name__}"[:200]
    finally:
        _metrics["busy"] = False


def metrics(now, wait=False):
    """metrics.py --json every 5 min in its own thread: its first run pages the whole market ledger (minutes), and the
    other files must not wait for it. The page shows the last good numbers meanwhile."""
    if not _metrics["busy"] and (now - _metrics["at"] >= METRICS_EVERY or _metrics["data"] is None):
        _metrics["at"], _metrics["busy"] = now, True
        if wait:
            _run_metrics(900)
        else:
            import threading
            threading.Thread(target=_run_metrics, args=(900,), daemon=True).start()
    return _metrics["data"] or {}


# ---------- the market ledger (public; the watch keeps logs/ledger.jsonl) ----------
def sale_fee(amount):
    return round(amount * 0.01 + 210, 2)


_ledger = {"pos": 0, "path": None, "seqs": set(), "rows": []}


def market_rows():
    """The market ledger as the shared metrics cache has it (.kit/metrics-ledger.jsonl, #70), read incrementally and
    deduplicated by seq (two readers may append the same page). Without the cache: the watch's logs/ledger.jsonl."""
    path = LEDGER_CACHE
    if not path.exists():
        return all_jsonl(LOGS / "ledger.jsonl")
    if _ledger["path"] != path:
        _ledger.update(pos=0, path=path, seqs=set(), rows=[])
    with open(path, "rb") as f:
        f.seek(_ledger["pos"])
        chunk = f.read()
    end = chunk.rfind(b"\n") + 1                        # a half-written last line waits for the next round
    _ledger["pos"] += end
    for line in chunk[:end].split(b"\n"):
        try:
            r = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        d = r.get("data") or {}
        keep = r.get("kind") in ("join", "settle") or d.get("shop") == NAME or d.get("name") == NAME
        if r.get("kind") == "order":                   # chart cards (app_viz flow): who had which order, when
            r, keep = {"seq": r.get("seq"), "ts": r.get("ts"), "kind": "order",
                       "data": {k: d.get(k) for k in ("order", "buyer", "expires")}}, True
        if keep and r.get("seq") not in _ledger["seqs"]:
            _ledger["seqs"].add(r.get("seq"))
            _ledger["rows"].append(r)
    _ledger["rows"].sort(key=lambda r: r.get("seq") or 0)
    return _ledger["rows"]


def ledger_data(now, names):
    """gen2's ledger_data, kept, plus sealed sales: receipts and days of this shop. A row is this shop's when its
    data.shop is the name or any URL the shop joined with (as metrics.py counts). A sealed settle ("private": true)
    carries only order, shop URL and a hash: it is listed as 봉인 판매 with no amount."""
    rows = market_rows()
    keys = {NAME} | {(r.get("data") or {}).get("url") for r in rows
                     if r.get("kind") == "join" and (r.get("data") or {}).get("name") == NAME}
    keys.discard(None)
    owned, costs = set(), {}
    for row in rows:
        d = row.get("data") or {}
        if row.get("kind") in ("supply", "restock") and d.get("shop") in keys:
            units = d.get("units") or []
            for u in units:
                uid = u["unit"] if isinstance(u, dict) else u
                owned.add(uid)
                if d.get("total") is not None:
                    costs.setdefault(uid, d["total"] / (d.get("qty") or len(units) or 1))
    receipts, days = [], {}
    for row in rows:
        kind, d = row.get("kind"), row.get("data") or {}
        mine = d.get("shop") in keys
        unit = d.get("unit")
        if kind == "settle" and mine and d.get("sealed"):
            date = kst(row["ts"]).date().isoformat()
            receipts.append({"kind": "settle", "sealed": True, "seq": row.get("seq"), "hash": str(row.get("hash", ""))[:8],
                             "ts": row["ts"], "date": date, "sku": None, "name": "봉인 판매", "units": [],
                             "buyer": None, "amount": None, "fee": None, "cost": None, "profit": None})
            day = days.setdefault(date, {"date": date, "settle": 0, "restock": 0, "expire": 0, "profit": 0,
                                         "profit_missing": 0, "amount_missing": {}})
            day["sealed"] = day.get("sealed", 0) + 1
            continue
        if kind == "settle" and not mine and unit not in owned:
            continue
        if kind != "settle" and not (mine and kind in ("supply", "restock", "expire")):
            continue
        kind = "restock" if kind == "supply" else kind
        units = d.get("units") or ([unit] if unit else [])
        sku = d.get("sku") or d.get("item") or ", ".join(dict.fromkeys(d.get("skus") or []))
        amount = d.get("amount") if kind == "settle" else d.get("total", d.get("cost"))
        fee = sale_fee(amount) if kind == "settle" and amount is not None else None
        cost = d.get("cost", costs.get(unit)) if kind == "settle" else amount
        profit = (round(amount - fee - cost, 2) if fee is not None and cost is not None else
                  -cost if kind == "expire" and cost is not None else None)
        date = kst(row["ts"]).date().isoformat()
        receipts.append({"kind": kind, "seq": row.get("seq"), "hash": str(row.get("hash", ""))[:8], "ts": row["ts"],
                         "date": date, "sku": sku, "name": d.get("name") or names.get(sku) or sku,
                         "units": [u.get("unit") if isinstance(u, dict) else u for u in units], "buyer": d.get("buyer"),
                         "amount": amount, "fee": fee, "cost": cost, "profit": profit})
        day = days.setdefault(date, {"date": date, "settle": 0, "restock": 0, "expire": 0, "profit": 0,
                                     "profit_missing": 0, "amount_missing": {}})
        if amount is None:
            day["amount_missing"][kind] = day["amount_missing"].get(kind, 0) + 1
        else:
            day[kind] = round(day[kind] + amount, 2)
        if profit is not None:
            day["profit"] = round(day["profit"] + profit, 2)
        elif kind != "restock":
            day["profit_missing"] += 1
    receipts.sort(key=lambda r: (r["ts"], r["seq"] or 0), reverse=True)
    live = owned - {u for r in receipts if r["kind"] in ("settle", "expire") for u in r["units"]}
    return ({"at": int(now), "receipts": receipts, "days": sorted(days.values(), key=lambda x: x["date"], reverse=True)},
            costs, live)


def shelf_data(now, names, costs, ledger_live):
    """The kit's inventory snapshot (.kit/inventory.json, requested from #68) and its live holds; no gen2 tool file."""
    snap = read_json(KIT / "inventory.json", {}) or {}
    units = snap.get("units") or []
    fresh = snap.get("at") and now - snap["at"] < 600
    holds = (read_json(KIT / "holds.json", {}) or {}).get("live", {})
    rows = []
    for x in units if fresh else []:
        unit, exp = x.get("unit"), x.get("expires_at")
        if exp is not None and exp <= now:
            continue
        cost = x.get("cost", costs.get(unit))
        h = holds.get(unit) or {}
        rows.append({"sku": x.get("sku"), "unit": unit, "name": x.get("name") or names.get(x.get("sku")) or x.get("sku"),
                     "grade": x.get("grade"), "expires_at": exp, "cost": cost,
                     "cat": (x.get("category") or "").split(">")[0] or None, "cat2": ((x.get("category") or "").split(">") + [""])[1] or None,
                     "kind": x.get("kind"), "grade0": ((x.get("cert") or {}).get("cert") or {}).get("grade"),
                     "supplied_at": x.get("supplied_at"),
                     "floor": math.ceil((cost + 210) / 0.99) if cost is not None else None, "price": None,
                     "locked": bool(h), "held": False, "locked_at": h.get("signed_at"), "checkout": h.get("id"),
                     "market_pct": None})
    rows.sort(key=lambda r: (r["expires_at"] is None, r["expires_at"] or 0, r["sku"] or "", r["unit"] or ""))
    out = {"at": int(now), "units": rows, "unmatched": [], "mismatch": [],
           "expiring": sum(now < (r["expires_at"] or 0) < now + 10800 for r in rows) if fresh else None}
    if not fresh:
        out["unread"] = {"ledger_units": len(ledger_live),
                         "why": "키트의 재고 사본(.kit/inventory.json)이 없거나 10분 넘게 낡았어요"}
    return out


_restock = {"at": 0, "w": None}


def buy_data(now, names, ledger):
    w = read_json(KIT / "window.json", {}) or {}
    window = {k: w[k] for k in ("opens_at", "closes_at")} if w.get("closes_at", 0) > now else None
    if window is None:
        if now - _restock["at"] >= 60:
            _restock["at"] = now
            try:
                with urllib.request.urlopen(MARKET + "/api/restock", timeout=5) as r:
                    j = json.load(r)
                if j.get("opens_at") and j.get("closes_at"):
                    _restock["w"] = {"opens_at": j["opens_at"], "closes_at": j["closes_at"]}
            except (OSError, ValueError):
                pass
        window = _restock["w"] if _restock["w"] and _restock["w"]["closes_at"] > now else None
    today = kst(now).date().isoformat()
    history = [{k: r[k] for k in ("ts", "sku", "name", "amount")} | {"result": "restock", "seq": r["seq"]}
               for r in ledger["receipts"] if r["kind"] == "restock" and r["date"] == today]
    return {"at": int(now), "date": today, "window": window, "history": history, "candidates": []}


# ---------- 현황 ----------
def lessons_now():
    """lessons.md blocks (## title / evidence: / belief:) with the kit's Korean from .kit/lessons.ko.json."""
    text = (HERE / "lessons.md").read_text(encoding="utf-8") if (HERE / "lessons.md").exists() else ""
    ko = {r.get("sha256"): r for r in ((read_json(KIT / "lessons.ko.json", {}) or {}).get("lines") or [])}
    out = []
    for block in re.split(r"(?m)^(?=## )", text):
        block = block.strip()
        if not block.startswith("## "):
            continue
        f, key = {}, None
        for line in block.splitlines():
            m = re.match(r"(## |evidence:|belief:)\s*(.*)", line, re.I)
            if m:
                key = m.group(1).lower()
                f[key] = line.strip()
            elif key and line.strip():
                f[key] += " " + line.strip()
        title = f["## "]
        k = ko.get(sha(title)) or {}
        ev = f.get("evidence:")
        kev = ko.get(sha(ev)) if ev else None
        b = re.match(r"belief:\s*([0-9.]+)", f.get("belief:", ""), re.I)
        out.append({"title": title[3:].strip(), "en": title[3:].strip(), "ko": k.get("ko"), "ko_by": k.get("ko_by"),
                    "evidence": re.sub(r"^evidence:\s*", "", ev or "", flags=re.I) or None,
                    "evidence_ko": (kev or {}).get("ko"),
                    "belief": float(b.group(1)) if b else None})
    return out


def lessons_block(now):
    """Lessons against the 21:00 reading's copy (.kit/app-lessons-21.json, taken by this script once a day)."""
    cur = lessons_now()
    snap_p = STATE / "app-lessons-21.json"
    snap = read_json(snap_p, {}) or {}
    n = kst(now)
    if n.hour >= 21 and snap.get("day") != n.date().isoformat():
        new = {"day": n.date().isoformat(), "at": int(now), "lessons": {x["title"]: x["belief"] for x in cur}}
        if snap:
            new["before"] = snap                      # keeps one reading back: 21:00 shows what changed since yesterday
        write_json(snap_p, new)
        snap = new
    base = snap.get("before") if snap.get("day") == n.date().isoformat() and n.hour >= 21 else snap
    prev = (base or {}).get("lessons")
    rows = []
    for x in cur:
        p = prev.get(x["title"]) if prev else None
        if prev is None or x["title"] not in prev:
            state = "새로"
        elif x["belief"] is None or p is None or abs(x["belief"] - p) < 0.02:
            state = "그대로"
        else:
            state = "굳어짐" if x["belief"] > p else "옅어짐"
        rows.append({"id": f"L{len(rows) + 1}", "en": x["en"], "ko": x["ko"], "ko_by": x["ko_by"],
                     "wait": x["ko"] is None, "belief": x["belief"] if x["belief"] is not None else 0.0, "prev": p,
                     "evidence": x["evidence"], "evidence_ko": x["evidence_ko"], "state": state})
    for t, p in (prev or {}).items():
        if t not in {x["title"] for x in cur}:
            rows.append({"id": f"L{len(rows) + 1}", "en": t, "ko": None, "ko_by": None, "wait": False,
                         "belief": 0.0, "prev": p, "evidence": None, "state": "빠짐",
                         "why": "이번 고정화에서 빠졌어요"})
    since = ("처음 고정화 뒤" if not base else
             ("어제" if kst(base["at"]).date() < n.date() else "오늘") + " 21:00 함께 읽기 이후")
    return rows, since


def summary_slots():
    """notes-summary.md: '[kind] value | ev …' lines. The label is Korean from SLOT_KO; the value stays English."""
    try:
        text = (HERE / "notes-summary.md").read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        line = line.strip().lstrip("-* ").strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"\[([\w-]+)\]\s*(.*)", line)
        kind, rest = (m.group(1).lower(), m.group(2)) if m else ("note", line)
        ev = None
        em = re.search(r"\|\s*(?:ev|evidence|source)[:\s]\s*(.+)$", rest, re.I)
        if em:
            ev, rest = em.group(1).strip(), rest[:em.start()].strip()
        out.append({"kind": kind, "ko_kind": SLOT_KO.get(kind, kind), "en": rest.strip(" |"), "ko": None,
                    "ko_by": None, "ev": ev or "근거 없음"})
    return out[:12]


def sign_checks(since):
    rows = [r for r in all_jsonl(KIT / "sign-check.jsonl") if r.get("ts", 0) >= since]
    c = Counter()
    for r in rows:
        c[(r.get("check") or r.get("event"), r.get("result") or r.get("event"))] += 1
    get = lambda *keys: sum(v for (k, res), v in c.items() if k in keys and res == "refused")
    warn = lambda *keys: sum(v for (k, res), v in c.items() if k in keys and res == "warning")
    unread = warn("inventory_unread")
    return [
        {"id": "unit", "name": "유닛 사실", "keys": ["unit_in_stock", "unit_not_held"],
         "q": "결제서 유닛이 재고에 있고, 만료 전이고, 다른 결제서에 묶이지 않았나", "on_fail": "서명 거부",
         "refused": get("unit_in_stock", "unit_not_held"), "warned": 0,
         "basis": f"재고를 읽지 못하고 서명한 때 {unread}회" if unread else "3세대 시작 뒤"},
        {"id": "grade", "name": "등급 정직", "keys": ["claim_is_grade_now"], "q": "주장한 등급이 지금 재고 등급과 같은가",
         "on_fail": "서명 거부", "refused": get("claim_is_grade_now"), "warned": 0, "basis": "3세대 시작 뒤"},
        {"id": "price", "name": "가격 단위", "keys": ["price_whole_credits", "price_scale"],
         "q": "가격이 정수 credits이고 원가의 1/100~100배 안인가", "on_fail": "1,000배 차이만 거부, 100배는 경고",
         "refused": get("price_whole_credits", "price_scale"), "warned": warn("price_scale"), "basis": "3세대 시작 뒤"},
        {"id": "hold", "name": "홀딩 만료", "keys": ["released", "late_payment"],
         "q": "결제서마다 hold_until(기본 1시간)이 지나면 유닛을 푼다", "on_fail": "자동 해제, 기록",
         "released": c[("released", "released")], "warned": warn("late_payment"),
         "basis": "해제 뒤 늦은 송금 경고 포함" if warn("late_payment") else "3세대 시작 뒤"},
    ]


# thisjonghoon 12/08: 설계 › 메타 하네스 (DECISIONS 12/08 20:4x, professor: the kit helps the agent forge and choose)
META_FLAGS = {"M0": "kit.read_full", "M1": "kit.bdi", "M2": "kit.shortlist", "M3": "kit.mind_review", "M4": "kit.forge_review"}


def flag_on(name, default=True):
    f = (read_json(KIT / "flags.json", {}) or {}).get("flags", {}).get(name)
    if not f:
        return default
    if f.get("state") == "DISABLED":
        return False
    v = (f.get("variants") or {}).get(f.get("defaultVariant"))
    return bool(v) if v is not None else default


def flag_val(name, default=None):
    """thisjonghoon 12/10: a flag's current value (front.decide is a string, so flag_on would read 'off' as on)."""
    f = (read_json(KIT / "flags.json", {}) or {}).get("flags", {}).get(name)
    if not f or f.get("state") == "DISABLED":
        return default
    v = (f.get("variants") or {}).get(f.get("defaultVariant"))
    return default if v is None else v


MODE_KO = {"off": "꺼짐", "shadow": "기록만", "ab": "손님 절반", "on": "켜짐"}   # thisjonghoon 12/10 (설계 F3): flags-ui.js의 표와 같음


def first_ts(rows):
    """thisjonghoon 12/10 (설계 F8): the time of the first row a card actually read (its counts start there)."""
    ts = [float(r.get("ts") or 0) for r in rows if r.get("ts")]
    return min(ts) if ts else None


def front_items(now):
    """thisjonghoon 12/10 (owner: 교수님 권고, DECISIONS 12/10 10:3x): M5, the customer's first-move decision model.
    12/10 design fix (research/meta-harness-criterion-20261210.md §7): the fast path (old M6) is plumbing, not a
    meta-harness card; it shows in 자동으로 도는 것 (r4g3_structure.py)."""
    mode = flag_val("front.decide", "off")
    rows = all_jsonl(KIT / "decisions.jsonl")
    acted = sum(1 for r in rows if str(r.get("acted") or "").startswith("first_look"))
    errs = sum(1 for r in rows if str(r.get("acted") or "").startswith("error"))
    picks = {}
    for r in rows:
        if r.get("choice"):
            picks[r["choice"]] = picks.get(r["choice"], 0) + 1
    top = sorted(picks.items(), key=lambda kv: -kv[1])[:1]
    model = str(flag_val("front.decide_model", "typesafe/jev-1.14")).split("/")[-1]
    ask = "핸들러가 에이전트에게 넘긴 손님 메시지마다 Decision 모델이 에이전트 도구 중 먼저 할 것을 확률과 함께 골라요"
    q = {"off": "지금은 꺼져 있어 묻지 않아요. 켜면 " + ask,
         "shadow": ask + ". 지금은 고른 것을 기록만 해요",
         "ab": ask + ". 지금은 손님 대화 절반에서, 고른 것이 읽기 전용 도구이고 확률이 문턱 이상이면 "
                     "키트가 그 도구를 평소 인자로 먼저 돌려 본 결과를 메시지에 붙여요",
         "on": ask + ". 지금은 모든 대화에서, 고른 것이 읽기 전용 도구이고 확률이 문턱 이상이면 "
                     "키트가 그 도구를 평소 인자로 먼저 돌려 본 결과를 메시지에 붙여요"}.get(mode, ask)
    why = ("10주차 수업 그림 4를 따랐어요. 지난 손님 메시지 300건을 두 번씩 재 보니(600번) 에이전트가 실제로 한 첫수와 "
           "같은 걸 고른 게 43%였어요. 켜는 기준(먼저 돌릴 만큼 확신한 것 중 90%가 맞음)을 넘는 문턱이 없어 "
           + ("기록만 해요" if mode == "shadow" else "기록만으로 시작했어요"))
    return [
        {"id": "M5", "group": "inner", "name": "손님 첫수 Decision 모델", "state": mode if mode in MODE_KO else "on",
         "on": mode != "off", "q": q + ". 답과 결제서는 여전히 에이전트가 써요",
         "why": why,
         "count": [(len(rows), "번 판단"), (acted, "번 먼저 돌려 봄"), (errs, "번 오류")],
         "detail": [f"모델 {model}"] + [f"가장 많이 고른 보기 {k}({v}번)" for k, v in top],
         "since_ts": first_ts(rows)},
    ]


META_GROUPS = [   # thisjonghoon 12/10 (설계 F13·F16, criterion §7): the outer loop fixes the tools, the inner one uses them
    {"id": "outer", "title": "바깥 루프: 에이전트가 자기 도구를 고쳐 쓰게 돕기", "ids": ["M0", "M4"]},
    {"id": "inner", "title": "안쪽 루프: 손님 응대 때 자기 도구를 고르고 답하게 돕기", "ids": ["M1", "M2", "M3", "M5"]},
]


def meta_harness(now):
    reviews = all_jsonl(KIT / "forge-review.jsonl")
    if not reviews:
        return None
    start = min(float(r.get("ts") or now) for r in reviews)
    steps = [r for r in tail_jsonl(LOGS / "react.jsonl", 6_000_000) if float(r.get("ts") or 0) >= start]
    reads = [r for r in steps if r.get("action") == "read_tool"]
    paged = sum(1 for r in reads if isinstance(r.get("args"), dict) and r["args"].get("file"))
    bdi = sum(1 for r in steps if r.get("bdi"))
    talk = [r for r in tail_jsonl(LOGS / "talk.jsonl", 2_000_000) if float(r.get("ts") or 0) >= start]
    to_mind = sum(1 for r in talk if r.get("by") == "mind")
    mr_file = KIT / "mind-review.jsonl"
    mr = [r for r in all_jsonl(mr_file) if float(r.get("ts") or 0) >= start]
    by_tool = {}
    for r in reviews:
        by_tool[r.get("tool")] = r                      # the latest review of each tool
    last = sorted(by_tool.values(), key=lambda r: r.get("ts") or 0)
    lines = [f"{r.get('tool')} v{r.get('version')}: " + (f"고칠 점 {len(r.get('findings') or [])}개" if r.get("findings") else "지적 없음")
             for r in last[-3:]]
    items = [
        {"id": "M0", "group": "outer", "name": "자기 도구 끝까지 읽기",
         "q": "도구 읽기(read_tool)가 도구 파일을 3만 자까지 통째로 보여 주고, 파일 이름(file)과 위치(offset)로 이어 읽게 해요",
         "why": "counter를 읽으면 8,037자였는데 관찰 한도가 6,000자라 뒤가 잘렸어요. 그래서 고치지 못했어요",
         "count": [(len(reads), "회 읽음"), (paged, "회 이어 읽기")], "since_ts": first_ts(steps)},
        {"id": "M4", "group": "outer", "name": "forge 점검",
         "q": "도구를 만들(forge) 때 과한 정규식, 나열 패턴, 단어 목록, 박아 넣은 상품 코드(SKU)를 찾아 '고치라'고 분명히 말해요. 막지는 않아요",
         "why": "counter는 힌트 일곱 번 동안 정규식 한 줄씩만 고쳐졌어요. 점검기는 키트에 있어 에이전트가 고치지 못하고, "
                "통과 여부를 정하지 않아요(막지 않음). 판정은 여전히 원장과 서명 검사예요",
         "count": [(len(reviews), "회 점검")], "detail": lines, "since_ts": start},
        {"id": "M1", "group": "inner", "name": "BDI 칸",
         "q": "손님 말이 오면 행동 전에 믿음(belief), 바람(desire), 의도(intention)를 한 칸씩 적어요. 모델을 더 부르지 않아요",
         "why": "수업 마무리 덱의 BDI를 ReAct 한 스텝에 맞췄어요", "count": [(bdi, "스텝에 BDI")], "since_ts": first_ts(steps)},
        {"id": "M2", "group": "inner", "name": "후보 도구 다섯",
         "q": "대기 중인 메시지마다 에이전트가 만든 도구 중 관련 깊은 다섯 개를 붙여요(모델 없이 글자쌍 비교)",
         "why": "도구는 에이전트가 만들고, 키트는 고르기만 도와요", "count": [(to_mind, "건이 후보와 함께 에이전트에게")],
         "since_ts": first_ts(talk)},
        {"id": "M3", "group": "inner", "name": "핸들러 초안 검토",
         "q": "핸들러가 결제서 없이 대화를 열어 둔 답은 초안으로 에이전트에게 가요. 시간 안에 답이 없으면 초안이 나가요",
         "why": "12/02~12/08 손님 답 400 중 336을 규칙 핸들러가 썼고, 그중 134가 '찾지 못했다'였어요",
         "count": [(len(mr), "건 검토"), (sum(1 for r in mr if r.get("mind_answered")), "건 에이전트가 답")],
         "since_ts": first_ts(mr)},
    ]
    for it in items:
        it["on"] = flag_on(META_FLAGS[it["id"]])
        it["state"] = "on" if it["on"] else "off"
    items += front_items(now)                           # thisjonghoon 12/10
    by_id = {it["id"]: it for it in items}
    items = [by_id[i] for g in META_GROUPS for i in g["ids"] if i in by_id]
    for it in items:                                    # 12/10 (설계 F8): each card counts from its own first row
        ts = it.pop("since_ts", None)
        it["since"] = when(ts, now) if ts else None
        it["since_note"] = f"{when(ts, now)}부터 센 숫자예요" if ts else "아직 기록 없음"
    states = [it["state"] for it in items]
    return {"since": when(start, now), "items": items,
            "groups": [{"id": g["id"], "title": g["title"], "ids": [i for i in g["ids"] if i in by_id]} for g in META_GROUPS],
            "summary": {k: states.count(k) for k in ("on", "ab", "shadow", "off")},
            "title": "메타 하네스: 도구를 고쳐 쓰게 돕기 둘, 고르게 돕기 넷",
            "source": ".kit/forge-review.jsonl · mind-review.jsonl · decisions.jsonl · logs/react.jsonl · talk.jsonl",
            "note": "메타 하네스는 에이전트가 만든 도구 위에서 키트가 돕는 장치예요. 수업 2주차의 바깥 루프(도구를 고쳐 쓰기)를 "
                    "돕는 것이 둘, 손님 응대 루프에서 도구를 고르고 답하게 돕는 것이 넷이에요. 도구는 여전히 에이전트만 만들고, "
                    "답과 결제서도 에이전트가 써요."}


def tools_counts(now):
    d = HERE / "tools"
    names = {p.name for p in d.iterdir() if p.is_dir() and not p.name.startswith(".")} if d.exists() else set()  # gen3: .deprecated is not a tool
    used = set()
    for r in tail_jsonl(LOGS / "react.jsonl", 4_000_000):
        if now - float(r.get("ts") or 0) <= 86400 and r.get("action") in names:
            used.add(r["action"])
    return len(names), len(used)


def last_react(now):
    rows = tail_jsonl(LOGS / "react.jsonl", 200_000)
    return max((float(r.get("ts") or 0) for r in rows), default=0) or None


def consolidations():
    rows = tail_jsonl(KIT / "consolidate.jsonl", 200_000)
    ok = [r for r in rows if r.get("ok") and not r.get("skipped")]
    last = next((r for r in reversed(ok) if r.get("kind") in ("lessons", "digest")), None)
    dig = next((r for r in reversed(ok) if r.get("kind") == "digest"), None)
    err = rows[-1] if rows and not rows[-1].get("ok") else None
    return last, dig, err, (rows[-1] if rows else None)


def digest_today(now):
    """The latest digests/YYYY-MM-DD.md, line by line with .kit/digest-ko/<day>.json (kit or model Korean)."""
    d = HERE / "digests"
    files = sorted(d.glob("*.md")) if d.exists() else []
    if not files:
        return None
    f = files[-1]
    ko = {r.get("sha256"): r for r in ((read_json(KIT / "digest-ko" / (f.stem + ".json"), {}) or {}).get("lines") or [])}
    lines = []
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        k = ko.get(sha(line)) or {}
        lines.append({"en": line, "ko": k.get("ko"), "ko_by": k.get("ko_by")})
    return {"day": f.stem, "lines": lines}


def wallet_rank(now):
    rows = [e for e in tail_jsonl(LOGS / "wallet.jsonl", 400_000) if e.get("wallet") == "shop"]
    bal = rows[-1]["tokrw"] if rows else None
    rank = (tail_jsonl(KIT / "rank.jsonl", 20_000) or [{}])[-1]
    of = None
    try:
        with urllib.request.urlopen(MARKET + "/api/board", timeout=8) as r:
            of = sum(1 for x in json.load(r).get("shops", []) if x.get("rank"))
    except (OSError, ValueError):
        pass
    return ({"tokrw": round(bal, 1), "start": START_TOKRW} if bal is not None else None,
            {"rank": rank.get("rank"), "of": of} if rank.get("rank") else None)


GEN3_GOAL_SHA16 = "a7ac38336c76ef7f"   # goal v3 at the switch (r4-rebuild research/memory-remeasure-gen3.md, 2,041 chars)


def git_goal_gen3(start):
    """12/03 audit + owner: gen 3's goal revisions and the time it has stood since, from git. Commits after gen 3's start
    that changed agent.json's goal, oldest first. The goal gen 3 started with went in at the switch uncommitted and was
    committed on 12/03; that commit (goal sha256 GEN3_GOAL_SHA16) is the starting point, not a revision.
    Returns (revisions, frozen_since_ts)."""
    def run(*a):
        return subprocess.run(["git", "-C", str(HERE), *a], capture_output=True, text=True, timeout=10).stdout

    def goal_at(ref):
        try:
            return json.loads(run("show", f"{ref}:./agent.json")).get("goal")
        except ValueError:
            return None
    try:
        commits = run("log", "--reverse", f"--since={int(start)}", "--format=%H %ct", "--", "agent.json").split("\n")
        changed = [(c, int(t)) for c, t in (x.split() for x in commits if x.strip()) if goal_at(c) != goal_at(c + "^")]
        if changed and sha(goal_at(changed[0][0]) or "")[:16] == GEN3_GOAL_SHA16:
            changed = changed[1:]                       # the commit that recorded the goal gen 3 started with
        return len(changed), (changed[-1][1] if changed else start)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, None


def status_data(now, ledger, live_units, wait=False):
    start = started()
    m = metrics(now, wait)
    c2, goal, last24 = dict(m.get("c2") or {}), m.get("goal") or {}, m.get("last24h") or {}
    since_h = max(0.0, round((now - start) / 3600, 1))
    if c2.get("no_checkout_h") is not None and (c2.get("last_checkout") or 0) < start:
        c2["no_checkout_h"] = min(c2["no_checkout_h"], since_h)      # gen 2's pause is not gen 3's
    if c2.get("hold_source") != ".kit/holds.json":
        c2["hold_max_h"] = None                                     # only the gen 3 kit's holds count
    agent = read_json(HERE / "agent.json", {}) or {}
    goal_chars = len(agent.get("goal") or "") or goal.get("goal_chars")
    last_run = last_react(now)
    up = last_run is not None and now - last_run < 1800
    stock = bool(c2.get("live_units") if c2 else live_units)
    quiet = c2.get("no_checkout_h")
    self_stop = quiet is not None and quiet >= SELF_STOP_H    # C2: the shop stopped itself (gen 3 has no pause rule)
    why = ("키트가 30분 넘게 움직이지 않았어요" if not up else "선반에 팔 유닛이 없어요" if not stock else
           f"키트는 돌지만 {quiet:g}시간째 결제서를 내지 않았어요" if self_stop else "키트가 돌고, 선반에 유닛이 있어요")
    settle = next((r for r in ledger["receipts"] if r["kind"] == "settle"), None)
    wallet, rank = wallet_rank(now)
    pulse = {"can_sell": bool(up and stock and not self_stop), "self_stop": self_stop, "can_sell_why": why,
             "last_settle": ({"at": kst(settle["ts"]).isoformat(), "credits": settle["amount"],
                              "item": (settle["name"] or "")[:30], "hours_ago": round((now - settle["ts"]) / 3600)}
                             if settle else None),
             "no_checkout_hours": c2.get("no_checkout_h"), "longest_hold_hours": c2.get("hold_max_h"),
             "wallet": wallet, "rank": rank, "source": "metrics.py C2 · logs/ledger.jsonl · logs/wallet.jsonl"}

    summary_p, notes_p, lessons_p = HERE / "notes-summary.md", HERE / "notes.md", HERE / "lessons.md"
    size = lambda p: len(p.read_text(encoding="utf-8")) if p.exists() else 0
    n_tools, active = tools_counts(now)
    lessons, since = lessons_block(now)
    memory = [
        {"id": "working", "name": "working", "ko": "지금 쓰는 기억", "file": "notes-summary.md",
         "writer": "에이전트, 실행 끝마다 칸 덮어쓰기", "loaded": "전부", "size": size(summary_p), "limit": SUMMARY_LIMIT,
         "unit": "자", "age": ago(mtime(summary_p), now)},
        {"id": "episodic", "name": "episodic", "ko": "겪은 일", "file": "notes.md · logs/", "writer": "에이전트와 키트",
         "loaded": "끝 500자만", "size": size(notes_p), "limit": None, "unit": "자", "age": ago(mtime(notes_p), now)},
        {"id": "semantic", "name": "semantic", "ko": "배운 것", "file": "lessons.md · goal의 사실",
         "writer": f"키트의 고정화 호출, {CONSOLIDATE_HOURS:g}시간마다", "loaded": "run 시작 때 한 번",
         "size": sum(1 for x in lessons if x["state"] != "빠짐"), "limit": None, "unit": "개",
         "age": ago(mtime(lessons_p), now)},
        {"id": "procedural", "name": "procedural", "ko": "하는 법", "file": "tools/", "writer": "에이전트 forge",
         "loaded": "활성 도구 목록만", "size": active, "limit": ACTIVE_TOOLS_LIMIT, "unit": "개 사용 중(하루 안에 에이전트가 직접 부름, 목록 상한)",
         "age": f"전체 {n_tools}개, 나머지는 검색으로만"},
    ]
    last_c, last_d, c_err, c_tail = consolidations()
    goal_revs, goal_last = git_goal_gen3(start)   # 12/03: from gen 3's start, the switch commit not counted
    cycles = [
        {"when": "실행 끝마다", "who": "에이전트", "what": "summary 칸 덮어쓰기, 상태가 바뀐 사건만 일지에", "approval": "없음",
         "last": when(last_run, now)},
        {"when": f"{CONSOLIDATE_HOURS:g}시간마다", "who": "키트의 고정화 호출",
         "what": "그 사이 사건을 다시 읽고 lessons.md를 다시 씀(한국어 함께)", "approval": "없음",
         "last": when(last_c["ts"], now) if last_c else "아직 없음",
         "next": when(last_c["ts"] + CONSOLIDATE_HOURS * 3600, now) + " 무렵" if last_c else None,
         **({"error": str(c_err.get("error"))[:80]} if c_err else {})},
        {"when": "21시", "who": "Hermes와 종훈 님", "what": "교훈과 하루 정리를 함께 읽기. 이상하면 앱 채팅으로 말하기",
         "approval": "읽기만", "last": when(last_d["ts"], now) if last_d else "아직 없음"},
        {"when": "거의 없음", "who": "종훈 님", "what": "goal 변경. 목적과 하지 않을 것 셋만", "approval": "종훈 님",
         "last": when(goal_last, now) if goal_last else "기록 없음"},
    ]
    checks = sign_checks(start)
    nudges = [r for r in tail_jsonl(LOGS / "nudges.jsonl", 2_000_000) if float(r.get("ts") or 0) >= start]
    # 12/03 audit: gen 3's days from metrics.py --gen-start; the first begins at gen 3's start (12/02 15:10), not at
    # midnight, so its first sale is not dropped. The last one is today, still running.
    days = m.get("gen_days") or {}
    gen3_days = sorted(days, key=lambda k: days[k].get("from", 0))
    g3 = lambda key: [days[k].get(key) for k in gen3_days][:8]
    metrics_rows = [
        {"id": "settle", "name": "정산", "unit": "건/일", "why": "순위와 가장 가까운 숫자 (상관 0.93)",
         "gen1": GEN1["settle"], "gen2": GEN2["settle"], "gen3": g3("settles"), "note": (f"지난 24시간 시간당 {last24['settles_per_h']}" if last24.get("settles_per_h") is not None else None)},
        {"id": "uptime", "name": "판매 가능한 시간", "unit": "%", "why": "멈추면 아무것도 팔지 못해요 (상관 0.89)",
         "gen1": GEN1["uptime"], "gen2": GEN2["uptime"], "gen3": g3("sellable_pct")},
        {"id": "expire", "name": "만료 원가", "unit": "credits/일", "why": "들여온 것과 팔린 것의 어긋남",
         "gen1": GEN1["expire"], "gen2": GEN2["expire"], "gen3": g3("expired_cost")},
        {"id": "forge", "name": "forge 시도", "unit": "행/일", "why": "탐색인가, 증식인가",
         "gen1": GEN1["forge"], "gen2": GEN2["forge"], "gen3": g3("forge_rows"),
         "note": (f"지난 24시간 검색 : forge = {last24['search']} : {last24['forge']}" if "search" in last24 else None)},
        {"id": "nudge", "name": "넛지", "unit": "회/일", "why": "감독에 얼마나 기대는가", "gen1": GEN1["nudge"], "gen2": GEN2["nudge"],
         "gen3": g3("nudges")},
        {"id": "goal", "name": "goal 글자 수", "unit": "자", "why": "덧대기의 신호", "gen1": GEN1["goal"], "gen2": GEN2["goal"],
         "gen3": [goal_chars] if goal_chars else [], "note": (f"3세대 개정 {goal_revs}회" if goal_revs is not None else None)},
    ]
    v2_now = read_json(KIT / "v2-remeasure.json", {}) or V2_REMEASURE
    scores = v2_now.get("scores") or {}
    v2 = {"baseline_at": V2_BASE["at"], "remeasure_at": v2_now.get("at"), "remeasure_plan": "재시작 1시간 뒤와 다음 날",
          "remeasure_total": v2_now.get("total"), "remeasure_note": v2_now.get("note"),
          "abilities": [{"name": a, "en": e, "q": [[q[0], q[1], q[2], scores.get(q[0])] for q in qs]}
                        for a, e, qs in V2_BASE["abilities"]],
          "source": "research/memory-baseline.md (기준선) · .kit/v2-remeasure.json (재측정)"}
    released = next(c["released"] for c in checks if c["id"] == "hold")
    price_w = next(c["warned"] + c["refused"] for c in checks if c["id"] == "price")
    v2_sum = v2_now.get("total", sum(v for v in scores.values() if isinstance(v, (int, float)))) if scores else None
    fixes = [
        # 12/03 audit: gen 2's longest run without a checkout was 36.0 h by 12:20 and 38.8 h when it stopped (15:07,
        # gen2-final-metrics C2); the "60 h" was the run without a sale (61.6 h). Gen 3's number is the run now.
        {"gen2": "결제서 0장 38.8시간", "gen2_why": "goal의 예외 문장을 근거로 스스로 멈추고, 사람 지시로만 풀렸어요. 정산은 61.6시간 없었어요",
         "gen3": "goal에 '멈춤'이라는 개념이 없어요. 그래도 멈추면 '스스로 멈춤' 감지가 주인에게만 알려요",
         "now_label": "지금 결제서 0장", "now": f"{c2['no_checkout_h']:g}시간" if c2.get("no_checkout_h") is not None else None,
         "gen2_value": "최장 38.8시간", "link": "pulse", "now_n": c2.get("no_checkout_h"), "gen2_n": 38.8, "unit": "시간"},
        # 12/03 audit: the 61 h lock sat on an expired unit (gen3-metrics.md); the one that held a sale back was 36 h.
        # Gen 2 had no automatic release, so its count is 0 (the old "2" was the two long locks).
        {"gen2": "홀딩 36시간", "gen2_why": "풀리지 않는 예약이 유닛을 묶었어요. 만료된 유닛에 남은 잠금은 61시간이었어요",
         "gen3": "결제서마다 풀리는 시각이 붙어요. 1시간이 지나면 키트가 유닛을 풀어요",
         "now_label": "자동 해제", "now": f"{released}회", "gen2_value": "0회(자동 해제 없음)", "link": "check-hold",
         "now_n": released, "gen2_n": 0, "unit": "회"},
        # 12/03 (owner): the 87 is gen 1's count (gen1-final: 단위와 데이터 의미 87), so this row is labelled 1세대
        {"gen2": "단위 혼동 87건", "gen2_why": "크레딧·tOKRW·원이 섞였어요", "from": "1세대",
         "gen3": "키트가 돌려주는 돈은 모두 credits 하나로. 가격 검사가 1,000배 차이를 막아요",
         "now_label": "가격 경고·거부", "now": f"{price_w}회", "gen2_value": "87회", "link": "check-price",
         "now_n": price_w, "gen2_n": 87, "unit": "회"},
        {"gen2": "일회용 도구 190개", "gen2_why": "지시 번호마다 도구가 하나씩 생겼어요",
         "gen3": "지시가 없어요. 하루 넘게 한 번만 쓴 도구는 목록에서 빠지고 검색으로만 찾아요",
         "now_label": "활성 도구", "now": f"{active} / {ACTIVE_TOOLS_LIMIT}", "gen2_value": "298개, 한도 없음",
         "link": "mem-procedural", "now_n": active, "gen2_n": 298, "unit": "개"},
        {"gen2": "메모 낡음 (V2 6/10)", "gen2_why": "요약을 서술로 다시 쓰며 열린 지시가 빠졌어요",
         "gen3": "summary는 칸 덮어쓰기, 칸마다 근거. 교훈은 키트가 주기마다 고정화",
         "now_label": "V2 질문", "now": f"{v2_sum:g}/10(문항 바뀜)" if v2_sum is not None else None, "gen2_value": "6/10", "link": "v2",
         "now_n": v2_sum, "gen2_n": 6, "unit": "/10", "more_is_better": True},
    ]
    return {
        "sample": False, "generated_at": kst(now).isoformat(timespec="seconds"), "gen3_started": start,
        "metrics_error": _metrics["error"], "pulse": pulse,
        "purpose": PURPOSE, "principles": PRINCIPLES, "never": NEVER,
        "goal": {"chars": goal_chars, "limit": GOAL_LIMIT, "revisions_week": None, "revisions_gen3": goal_revs,
                 "frozen_since": when(goal_last, now) if goal_last else "기록 없음", "gen2": "4,496자 · 사흘에 9판"},
        "memory": memory, "summary_slots": summary_slots(), "cycles": cycles, "checks": checks,
        "checks_source": ".kit/sign-check.jsonl", "meta": meta_harness(now),   # thisjonghoon 12/08
        "supervisor": {"alert_paths": 1, "woke_new_kind": None, "directives": 0, "nudges": len(nudges),
                       "gen2": "경보 4단, 80회 중 80회 깨움, 지시 101건, 넛지 110회"},
        "fixes_gen1": GEN1_FIXES, "generations": GENERATIONS + [
            {"name": "3세대", "span": kst(start).strftime("%m/%d %H:%M").lstrip("0") + " ~ 지금",
             "line": "사실·배관·측정은 환경이, 전략은 에이전트가 맡아요. 사고는 규칙이 아니라 기록으로 남겨요.",
             "facts": [], "end": None}],
        "fixes": fixes, "lessons": lessons, "lessons_since": since, "lessons_source": "lessons.md · .kit/lessons.ko.json",
        "digest": digest_today(now),
        "consolidate": c_tail, "metrics_days": [f"{i + 1}일째" for i in range(8)],
        "metrics_axis_note": "가로축은 세대가 시작한 날부터 며칠째인지예요. 첫날은 세대가 시작한 시각부터 세요. "
                             "1세대는 11/24 19:06~11/28 21:14, 2세대는 11/29~12/01(11/28 밤과 12/02는 빠짐), "
                             "3세대는 " + kst(start).strftime("%m/%d %H:%M").lstrip("0") + "부터, 마지막 날은 아직 진행 중이에요. "
                             "forge 시도는 실패와 다시 만들기를 포함한 forge 기록 줄 수예요.",
        "metrics": metrics_rows, "metrics_source": "metrics.py (GEN3 8절)", "v2": v2,
        "translate_note": "에이전트 파일은 영어예요. 교훈은 키트의 고정화 호출이 같은 호출에서 옮긴 한국어를, "
                          "칸 이름과 상태어는 이 화면의 사전을 써요. 옮기지 않은 줄은 원문 그대로예요.",
    }


def menu_data(now):
    calls = tail_jsonl(KIT / "calls.jsonl", 200_000)
    recent = [c for c in calls if now - float(c.get("ts") or 0) <= 3600]
    base = (recent or calls or [{}])[-1].get("base", "")
    secs = sorted(float(c.get("secs") or 0) for c in recent)
    model = "시장 데스크" if "ourolabs" in base else "우리 중계" if base else "기록 없음"
    watch = read_json(KIT / "watch-state.json", {}) or {}
    w_age = now - (watch.get("last_pass") or 0)
    last_c, _, c_err, _ = consolidations()
    rows = [
        {"k": "모델", "v": model, "sub": (f"지난 1시간 {len(recent)}회, 중앙 {secs[len(secs) // 2]:.0f}초" if secs else "지난 1시간 호출 없음")},
        {"k": "감시", "v": "정상" if w_age < 180 else "멈춤", "sub": f"마지막 확인 {ago(watch.get('last_pass'), now)}"},
        {"k": "고정화", "v": ago(last_c["ts"], now) if last_c else "아직 없음",
         "sub": (f"교훈 {last_c.get('lessons', '—')}개, {last_c.get('cli', '')}" if last_c else "")
                + (f" · 마지막 회차 실패: {str(c_err.get('error'))[:40]}" if c_err else "")},
    ]
    return {"at": kst(now).strftime("%H:%M"), "warn": bool(c_err) or w_age >= 180, "rows": rows}


_catalog = {"at": 0, "names": None}


def catalog_names(now):
    """sku -> name from the market's public catalog (GET /api/catalog, no token), kept a day in .kit/app-catalog.json.
    Gen 3 archives the shop's own catalog.json; it is read only as a last fallback."""
    p = STATE / "app-catalog.json"
    if _catalog["names"] is None:
        cached = read_json(p, {}) or {}
        _catalog.update(at=cached.get("at", 0), names=cached.get("names"))
    if now - _catalog["at"] >= CATALOG_EVERY or not _catalog["names"]:
        try:
            with urllib.request.urlopen(MARKET + "/api/catalog", timeout=20) as r:
                names = {x["sku"]: x.get("name") for x in json.load(r) if isinstance(x, dict) and x.get("sku")}
            if names:
                _catalog.update(at=now, names=names)
                write_json(p, {"at": int(now), "names": names})
        except Exception:                               # gen3 cutover: IncompleteRead is not an OSError
            _catalog["at"] = now - CATALOG_EVERY + 600     # try again in 10 minutes
    if _catalog["names"]:
        return _catalog["names"]
    return {x["sku"]: x.get("name") for x in (read_json(HERE / "catalog.json", []) or []) if isinstance(x, dict)}


def write_all(out, wait=False):
    now = time.time()
    names = catalog_names(now)
    ledger, costs, live = ledger_data(now, names)
    for name, data in (("ledger", ledger), ("shelf", shelf_data(now, names, costs, live)),
                       ("buy", buy_data(now, names, ledger)), ("status", status_data(now, ledger, live, wait)),
                       ("menu", menu_data(now)), ("viz", viz_data(now, ledger))):
        write_json(out / f"{name}.json", data)


def viz_data(now, ledger):
    """app/viz.json: one key per chart card (app/cards.js, app/layout.json). Read-only; see app_viz.py."""
    import app_viz
    rows = market_rows()
    keys = {NAME} | {(r.get("data") or {}).get("url") for r in rows
                     if r.get("kind") == "join" and (r.get("data") or {}).get("name") == NAME}
    keys.discard(None)
    talk = all_jsonl(LOGS / "talk.jsonl")
    start = started() or now
    posts = app_viz.forum_posts(STATE, MARKET, now)
    out = {"at": int(now), "gen3_started": start}
    for key, fn in (("flow", lambda: app_viz.flow_data(talk, rows, keys, {}, posts, start, now)),
                    ("hours", lambda: app_viz.hours_data(talk, rows, keys, start, now)),
                    ("replies", lambda: app_viz.replies_data(talk, rows, keys, start, now)),   # 12/11: 손님 › 최근 응대
                    ("missed", lambda: app_viz.missed_data(talk, rows, keys, start, now)),     # 12/11: 다른 가게에서 산 품목
                    ("wallet", lambda: app_viz.wallet_data(tail_jsonl(LOGS / "wallet.jsonl", 3_000_000),
                                                           all_jsonl(KIT / "rank.jsonl"), start, now))):
        try:
            out[key] = fn()
        except Exception as e:                         # one card's data failing leaves the others
            out[key] = {"error": f"{type(e).__name__}: {e}"}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--once", action="store_true", help="write once and exit")
    ap.add_argument("--out", type=Path, default=HERE / "app", help="where to write (default: app/)")
    ap.add_argument("--state", type=Path, help="where this script keeps its own files (default: .kit/)")
    a = ap.parse_args()
    global STATE, LEDGER_CACHE
    if a.state:                                       # a check: nothing is written into the shop's .kit/
        STATE, LEDGER_CACHE = a.state, a.state / "metrics-ledger.jsonl"
    if a.once:
        write_all(a.out, wait=True)
        return
    print("[app] writing app/status.json, shelf, ledger, buy and menu every 30 s", flush=True)
    while True:
        try:
            write_all(a.out)
        except Exception as e:                         # one bad read must not stop the app's data
            print(f"[app] not written: {type(e).__name__}: {e}", flush=True)
        time.sleep(30)


if __name__ == "__main__":
    main()
