#!/usr/bin/env python3
"""Owner tasks for the shop agent, followed until a check in code says they are done.

    .venv/bin/python ops/tasks.py                     list open and recent tasks
    .venv/bin/python ops/tasks.py add "<text>" --check fast_restock [--args '{"min": 18}']
    .venv/bin/python ops/tasks.py close <id> [--why "..."]

Why: on 11-25 the agent dropped instructions (it judged a 30-minute-old owner message "expired" and slept), and only a
person checking by hand noticed. Now every instruction the auditor, a detector or a person gives is a task with a
check. ops/watch.py (check_tasks) runs the checks every 10 minutes: a passed check closes the task; an open task is
told to the agent again every RETELL seconds (never in the 2 minutes before a restock window), and after MAX_TELLS
the heavy model is called in and the owner alerted. A task with check "manual" closes only by the auditor or a person.

Checks (CHECKS below), all from data the agent cannot fake:
  fast_restock      no fast seller short, or a lot of a fast seller bought after the task
  price_gap_clear   no offer in the last 30 minutes above the rival match (ops/detect.py price_gap)
  complaints_drop   no checkout-failure complaint for 2 hours after the task
  orders_pass       the multi-item order test, run on a version forged after the task, passes args.min cases
  probe_holds_zero  a probe ran after the task and no unit is held for a test customer
  forum_recent      our forum sign posted within 15 minutes
  forged            tools/<args.tool>/forge.json changed after the task
  offer_field       an offer after the task carries field args.field
  manual            never by itself
"""
import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

RETELL = 60 * 60
MAX_TELLS = 4
EXPIRE = 24 * 3600


def path(cfg):
    return cfg["state_dir"] / "tasks.json"


def load(cfg):
    return S.read_json(path(cfg), []) or []


def save(cfg, tasks):
    S.write_json_atomic(path(cfg), tasks[-200:])


# tool or code work: reaches the agent with its full text in the heavy work slot (ops/watch.py check_tasks), not in the
# routine reminders, where ROUTINE_SCOPE makes the agent refuse it (11-26 18:23-21:23: 14 of its 23 replies were refusals)
TOOL_RE = re.compile(r"도구|tools/|restock|a2a_|forge|logic\.py|코드|handler|shop_a2a")
# 12-01: with the heavy model off (params.escalation.heavy_off, owner 11-28) no work slot ever opens, so a tool task was told
# once and then starved (#443 sat 165 min while the agent cycled pulse/restock/sleep). The owner's tool tasks are then told
# again by follow(): the oldest one, full text, every TOOL_RETELL seconds, never just before or during a restock window.
TOOL_RETELL, TOOL_MAX_TELLS = 1200, 8
# 12-01 19:55: a reminder that arrived a few minutes before a restock window was answered "the window first, then the task"
# and the task was gone after the window (#444 twice). The reminder now rings right after a window closes (ops/watch.py
# task_bell), one task at a time until it is done: the open owner tool task with the lowest "prio" (default 5), then id.


def owner_tool_task(t):
    return (t.get("status") == "open" and t.get("check") != "manual" and str(t.get("text") or "").startswith("[사장")
            and bool(TOOL_RE.search(str(t.get("text") or ""))))


# 12-02: the kit shows the agent only the first 1,500 characters of a message (scripts/round4/agent_kit.py:430,
# self.text[:1500]). #447 was 2,191 characters with head and tail, and the bell's "do it now, do not sleep" note came after
# that: the agent saw a text cut inside item (8), asked for the full text once, acknowledged 40 reminders in 13.5 h and
# forged nothing, while #444 (prio 3, also cut) never got a turn. So: the "now" note goes in FRONT (lead), a task whose
# message cannot fit is never told (the operator must split it), and a task told TOOL_MAX_TELLS times steps behind the
# others and is then told at most once an hour.
MSG_MAX = 1500
BELL_MORE = 5                                         # go-on reminders inside one gap between windows (ops/watch.py task_bell)
BELL_LEAD = ("[지금 할 일] 입고 창이 방금 닫혔고 다음 창까지 약 {left}분 있습니다. 잠들지 말고(sleep 하지 말고) 바로 이 과제를 "
             "하세요: 도구를 읽고, 고치고, 시험합니다. 다음 창 1분 전에 멈춰 restock 을 부르고 창이 끝나면 이어서 합니다. ")


def fits(t):
    """The longest message this task can produce (a late reminder with the bell's lead) fits what the agent is shown."""
    return len(task_message(dict(t, tells=99), again=True, lead=BELL_LEAD.format(left=22))) <= MSG_MAX


def next_tool_task(cfg, now=None):
    """The one owner tool task the agent should be working on now, or None."""
    now = now or time.time()
    cand = [t for t in load(cfg) if owner_tool_task(t) and fits(t)]
    fresh = [t for t in cand if int(t.get("tells") or 0) < TOOL_MAX_TELLS]
    if fresh:
        return min(fresh, key=lambda t: (t.get("prio", 5), t["id"]))
    late = [t for t in cand if now - (t.get("told_at") or 0) >= RETELL]
    return min(late, key=lambda t: (t.get("told_at") or 0)) if late else None


def mark_told(cfg, tid, now=None):
    tasks = load(cfg)
    for t in tasks:
        if t["id"] == tid:
            t["tells"] = int(t.get("tells") or 0) + 1
            t["told_at"] = int(now or time.time())
    save(cfg, tasks)


def add(cfg, text, check="manual", args=None, by="operator", tell=None):
    """Open a task (unless the same check with the same args is already open) and tell the agent at once."""
    if check not in CHECK_KO:                             # 11-26: 'llm_pace' did not exist and was retold every 2 h
        check = "manual"
    tasks = load(cfg)
    for t in tasks:
        if t["status"] == "open" and t["check"] == check and (t.get("args") or {}) == (args or {}) and check != "manual":
            return t
    t = {"id": (max([x["id"] for x in tasks] or [0]) + 1), "text": text, "check": check, "args": args or {}, "by": by,
         "created": int(time.time()), "status": "open", "tells": 0, "told_at": 0}
    tasks.append(t)
    save(cfg, tasks)
    if tell:
        tell(task_message(t))
        t["tells"], t["told_at"] = 1, int(time.time())
        save(cfg, tasks)
    return t


def task_message(t, again=False, lead=""):
    head = f"[사장 과제 #{t['id']}" + (f", {t['tells'] + 1}번째 알림: 아직 확인되지 않았습니다" if again else "") + "] "
    tail = f" (완료 확인: {CHECK_KO.get(t['check'], t['check'])}. 판매와 입고 창이 먼저이고, 그다음 바로 하세요.)"
    return head + lead + t["text"] + tail


CHECK_KO = {"row_expiry": "한 품목이 두 등급으로 나갈 때 줄마다 그 줄 물건의 기한이 맞음",
            "promise_probe": "기다린 시험 손님(운영점검-약속)에게 사과 줄과 실제로 깎인 값(prm 기록)이 나감",
            "fast_restock": "빨리 팔리는 상품이 모자라지 않거나 그 로트를 산 기록", "price_gap_clear": "30분 동안 경쟁가보다 비싼 제안 없음",
            "complaints_drop": "2시간 동안 결제 거절 불만 없음", "orders_pass": "새 판의 여러 품목 주문 시험 통과",
            "probe_holds_zero": "시험 손님에게 묶인 단위 없음", "forum_recent": "포럼에 30분간 우리 글 3개 이상", "forged": "도구 새 판", "checkout_short": "새 응대 도구가 준 결제서가 가게 지갑으로 검증되고 400자 미만", "restock_fresh_ok": "새 매입 도구로 산 식품 12개 이상이 남은 기한 기준(fresh_min_by_shelf)을 지킴", "phrases_ok": "작업 뒤 손님 말투 시험(ops/phrase_test.py) 전부 통과", "c_clear_ok": "손님처럼 C등급 떨이를 물으면 처분가(원가×0.6) 결제서가 나옴", "forum_format_ok": "작업 30분 뒤부터 우리 간판 글 6개가 모두 승인 형식('[yms979')", "restock_lots_ok": "작업 뒤 매입 창 2번에서 창당 견적 12번 이상, 주력 품목을 3~4개 묶음으로 시도",
            "offer_field": "새 제안 기록에 필드가 생김", "window_quotes": "새 매입 도구가 한 창에서 견적을 14번 이상 받음", "mem_cover": "산 적 있는 손님에게 나간 새 제안의 95% 이상에 단골 할인이 붙음", "code_has": "새로 고친 도구 코드가 정한 설정이나 파일을 읽음", "reply_says": "운영이 손님처럼 물었을 때 새 응대 도구의 답에 금지한 말이 없고 정한 말이 있음", "manual": "진단 역할이 확인",
            "window_budget_ok": "최근 3개 창 매입이 창당 한도 이내", "market_avg_line": "손님처럼 물으면 우리가 쌀 때 시장 평균 한 줄이 붙음", "forum_reply_ok": "새 답글이 우리 언급 글이나 질문 글에만, 판에 박힌 문구 없이", "forum_replied": "그 글들에 우리 답글이 달림", "forum_issue_gone": "2시간 동안 같은 불만이 3건 미만", "depth_ok": "잘 팔리는 품목 재고가 목표의 80% 이상", "offer_match_ok": "2시간 동안 손님 단어와 다른 1번 제안 15% 미만", "forum_winback": "손님 글 답글과 계란 가격 글이 포럼에 있음", "forum_no_rank": "새 포럼 글에 1위 문구 없음", "clear_applied": "12시간 안에 상할 단위를 원가 이하로 제안한 기록", "replies_rule": "고친 뒤 실제 손님 답이 정한 규칙을 지킴", "c_clear_price": "떨이 대상 C 단위가 실제 제안에서 원가 x 비율로 나감", "ab_out_price": "남은 재고(A·B) 떨이 대상이 실제 제안에서 원가 x 비율로 나감", "before_c_price": "C가 되기 직전 A·B 단위가 실제 제안에서 원가 x 단계 비율 이하로 나감", "fefo_order": "같은 품목·등급이면 C까지 가장 짧은 단위가 실제 제안에 먼저 나감", "price_steady": "같은 손님이 같은 물건을 24시간 안에 다시 물으면 값이 오르지 않음", "pay_retry": "손님처럼 제안을 받고 '결제 거절'을 말하면 같은 상품 주문서를 다시 받음",
            "repeat_quotes": "새 매입 도구가 한 창에서 같은 품목을 2번 이상 견적함"}


def checkout_probe(cfg, text="둥굴레차 있어요?"):
    """Ask our own handler as the probe customer and look at the checkout it signs: {"chars", "valid", "keys"}, or None.
    12-01: 142 of 417 customers in 24 h (34%) said the checkout was "not signed by the shop's wallet" - the signature is
    fine; the customer's model mis-copies the 871-character string into its buy call. Shorter = fewer broken copies."""
    import base64
    try:
        sys.path.insert(0, str(Path(cfg["dir"]).resolve().parents[2] / "scripts" / "round4"))
        import maroo
        from ask_shop import ask
        run = S.read_json(cfg["state_dir"] / "run.json", {}) or {}
        took, state, said, data = ask(run.get("port") or 8810, text, "운영점검-결제서", 60)
        jwt = (data or {}).get("checkout_jwt")
        if not jwt:
            return None
        _, shops, _ = S.fetch(f"{cfg['market']}/api/shops", timeout=20)
        pub = next((x.get("pubkey") for x in (shops or {}).get("shops") or [] if x.get("name") == cfg["name"]), None)
        h, b, sig = jwt.split(".")
        pad = lambda x: x + "=" * (-len(x) % 4)
        claims = json.loads(base64.urlsafe_b64decode(pad(b)))
        return {"chars": len(jwt), "valid": bool(pub and maroo.verify_bytes(pub, base64.urlsafe_b64decode(pad(sig)), f"{h}.{b}".encode())),
                "keys": sorted(claims)}
    except Exception:  # noqa: BLE001
        return None


def reply_probe(cfg, text, who="운영점검-응대"):
    """What our live handler says to the probe customer: the reply text, or None."""
    try:
        from ask_shop import ask
        run = S.read_json(cfg["state_dir"] / "run.json", {}) or {}
        took, state, said, data = ask(run.get("port") or 8810, text, who, 60)
        return str(said) if said else None
    except Exception:  # noqa: BLE001
        return None


def instock_word(cfg):
    """A word for a food item we hold fresh in A/B (list < 30,000, > 48 h left), from its catalog name: the first word of
    two or more Korean letters that is not a bracketed brand. None when there is none."""
    try:
        now = time.time()
        inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
        ok = sorted((u for u in inv if u.get("kind") == "food" and str(u.get("grade") or "")[:1] in ("A", "B")
                     and 0 < int(u.get("list_price") or 0) < 30000 and float(u.get("expires_at") or 0) > now + 48 * 3600),
                    key=lambda u: u.get("sku"))
        for u in ok:
            n = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", str(u.get("name") or ""))
            w = next((x for x in re.findall(r"[가-힣]{2,}", n) if x not in ("국내산", "국산", "정식수입", "무료배송")), None)
            if w:
                return w
    except Exception:  # noqa: BLE001
        pass
    return None


ROW_EXP = re.compile(r"([ABC])등급 · 기한 (\d+)월 (\d+)일 (\d+)시")


def row_expiry_probe(cfg, now, limit=2):
    """12-02 15:01: '백미 2kg 있어요?' answered 'A등급 · 기한 12월 30일 17시' and 'B등급 · 기한 12월 30일 17시' while the B unit
    expires 12-20 11:05 - the second row of a SKU showed the first row's unit. Ask for SKUs we hold in two grades whose
    units expire on different days and compare each row's date with the units of ITS grade.
    Returns (rows checked, rows wrong, what was said)."""
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    by, name = {}, {}
    for u in inv:
        e, g = float(u.get("expires_at") or 0), str(u.get("grade") or "")[:1]
        if u.get("kind") != "food" or g not in ("A", "B", "C") or e <= now + 3600:
            continue
        d = time.gmtime(e + 9 * 3600)
        by.setdefault(u.get("sku"), {}).setdefault(g, set()).add((d.tm_mon, d.tm_mday))
        name[u.get("sku")] = str(u.get("name") or "")
    cand = [s for s, gs in by.items() if len(gs) >= 2 and name.get(s)
            and not any(gs[x] & gs[y] for x in gs for y in gs if x < y)]            # a mix-up must be visible
    n = bad = 0
    said = []
    for sku in sorted(cand, key=lambda s: -len(by[s]))[:limit]:
        r = reply_probe(cfg, f"{name[sku]} 있어요?")
        if not r:
            continue
        said.append(str(r)[:200])
        for line in re.split(r"\n|(?=\d\) )", str(r)):
            m = ROW_EXP.search(line)
            if not m or name[sku][:14] not in line or m.group(1) not in by[sku]:
                continue
            n += 1
            bad += (int(m.group(2)), int(m.group(3))) not in by[sku][m.group(1)]
    return n, bad, said


def fresh_bar(params, shelf_hours):
    """The share of its catalog shelf life a food unit must have left when we buy it (owner 12-01: no unit that turns C
    before it sells). params.restock_lots.fresh_min_by_shelf {"48", "168", "long"}, else fresh_min_default."""
    rl = (params or {}).get("restock_lots") or {}
    by = rl.get("fresh_min_by_shelf") if isinstance(rl.get("fresh_min_by_shelf"), dict) else {}
    try:
        d = float(rl.get("fresh_min_default"))
    except (TypeError, ValueError):
        d = 0.45
    k = "48" if (shelf_hours or 0) <= 48 else "168" if (shelf_hours or 0) <= 168 else "long"
    try:
        return float(by.get(k, d))
    except (TypeError, ValueError):
        return d


def bought_fresh(cfg, since):
    """[(sku, share of shelf life left when bought, bar)] for the food units the market handed us after `since`. From the
    public ledger (supply rows) and the unit's expiry (our inventory, or its sale on the ledger): the agent cannot fake it."""
    params = S.read_json(OPS / "params.json", {}) or {}
    inv = {u.get("unit"): u for u in (((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or [])}
    db = market_db.connect(cfg)
    try:
        shelf = {r["sku"]: (r["kind"], r["shelf_hours"]) for r in db.execute("select sku, kind, shelf_hours from catalog")}
        bought = {}
        for r in db.execute("select ts, data from ledger where kind='supply' and ts>?", (since,)):
            d = json.loads(r["data"] or "null") or {}
            if d.get("shop") != cfg["name"]:
                continue
            for u in d.get("units") or []:
                bought[u] = (r["ts"], d.get("sku"))
        exp = {u: x.get("expires_at") for u, x in inv.items() if u in bought}
        for r in db.execute("select data from ledger where kind='settle' and ts>?", (since,)):
            d = json.loads(r["data"] or "null") or {}
            if d.get("unit") in bought and d.get("expires_at"):
                exp[d["unit"]] = d["expires_at"]
    finally:
        db.close()
    out = []
    for u, (ts, sku) in bought.items():
        kind, hours = shelf.get(sku) or (None, None)
        if kind != "food" or not hours or not exp.get(u):
            continue
        out.append((sku, round((exp[u] - ts) / (hours * 3600.0), 3), fresh_bar(params, hours)))
    return out


def _forge_mtime(cfg, tool):
    try:
        return (cfg["dir"] / "tools" / tool / "forge.json").stat().st_mtime
    except OSError:
        return 0


def _first_change_after(cfg, t0):
    """12-04 11:40: the first tool forge or state/*.py write after the task (0 if none). replies_rule and price_steady
    counted answers only after the NEWEST change, and with ~48 forges/patches a day (last one minutes ago) they never
    reached their minimum: #477 sat 'not judged' 20 h with 0 bad answers in 258 since 07:48. Every answer after the first
    change after the task is judged now, so a later version that brings the fault back still fails the check."""
    ms = [p_.stat().st_mtime for p_ in list((cfg["dir"] / "tools").glob("*/forge.json")) + list((cfg["dir"] / "state").glob("*.py"))]
    after = [m for m in ms if m > t0]
    return min(after) if after else 0


def check(cfg, t, ws, now):
    """True when the task is done, False when not yet, None when it cannot be judged."""
    c, a, t0 = t["check"], t.get("args") or {}, t["created"]
    if c == "manual":
        return None
    if c == "forged":
        return _forge_mtime(cfg, a.get("tool", "shop_a2a")) > t0
    if c == "forum_format_ok":                    # 11-27: the last 6 top-level posts of ours, all in an owner-approved format
        _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?limit=150", timeout=20)
        if not isinstance(posts, list):
            return None
        ours = sorted([p for p in posts if p.get("author") == cfg["name"] and not p.get("thread") and (p.get("ts") or 0) > t0 + 1800],
                      key=lambda p: p["ts"])[-6:]
        if len(ours) < 6:
            return None
        return all(str(p.get("text") or "").startswith("[yms979") for p in ours)
    if c == "c_clear_ok":                         # 11-27: the bulk clearance post turns live only when a real quote shows it
        return bool(((S.read_json(OPS / "params.json", {}) or {}).get("forum_dispose") or {}).get("live"))
    if c == "phrases_ok":                         # 11-27: the customer-phrase test after the task, every case passed
        rows = [r for r in market_db.jsonl(cfg["dir"] / "logs" / "phrase_test.jsonl") if (r.get("ts") or 0) > t0]
        if not rows:
            return None
        return rows[-1].get("passed") == rows[-1].get("total")
    if c == "reply_says":                        # 12-02: the live handler's answers to probe questions (args.asks) hold none of
        newest = max((p_.stat().st_mtime for p_ in list((cfg["dir"] / "tools").glob("*/forge.json"))   # args.ban and one of args.want
                      + list((cfg["dir"] / "state").glob("*.py"))), default=0)
        if newest <= t0:                         # nothing forged or patched since the task: not asked yet (probes cost nothing
            return None                          # but each one is a customer turn in the logs)
        if now - (t.get("probed_at") or 0) < 600:
            return None
        t["probed_at"] = int(now)
        t_ask = time.time()
        who_ = a.get("who") or "운영점검-응대"            # 12-02: a probe that waits (promises.json) can be asked as itself
        inst = instock_word(cfg)                         # "{instock}": a food item with a fresh A/B unit now (12-03:
        if any("{instock}" in q for q in a.get("asks") or []) and not inst:   # #465 asked for 둥굴레차 when none was A/B)
            return None
        said = [reply_probe(cfg, q.replace("{instock}", inst or ""), who_) for q in a.get("asks") or []]
        t["probe_said"] = [str(x)[:160] for x in said]
        if not said or any(x is None for x in said):
            return None
        want, want_all = a.get("want") or [], [w.replace("{instock}", inst or "") for w in a.get("want_all") or []]
        ok = all(not any(b in x for b in a.get("ban") or []) and (not want or any(w in x for w in want))
                 and all(w in x for w in want_all) for x in said)
        if ok and a.get("prm"):                          # the extra discount really written (an offer row with prm)
            ok = any(o.get("who") == who_ and o.get("prm") and (o.get("t") or 0) >= t_ask - 5
                     for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")[-400:])
        return ok
    if c == "replies_rule":                      # 12-02: real customers' answers after a fix that contain args.if: none holds
        newest = _first_change_after(cfg, t0)    # args.ban, and at most args.max of them miss args.need
        if not newest:
            return None
        rows = [r for r in market_db.jsonl(cfg["dir"] / "state" / "replies.jsonl")[-3000:]
                if (r.get("t") or 0) > newest and a.get("if", "") in (r.get("a") or "")
                and not market_db.is_probe(r.get("who") or "")]
        if len(rows) < int(a.get("min", 10)):
            return None
        if any(b in r["a"] for r in rows for b in a.get("ban") or []):
            return False
        if a.get("ban_re") and any(re.search(a["ban_re"], r["a"]) for r in rows):
            return False
        if a.get("need"):
            return sum(1 for r in rows if not re.search(a["need"], r["a"])) / len(rows) <= float(a.get("max", 0.4))
        return True
    if c == "c_clear_price":                     # 12-03: C units of clear.c_any_ratio_sku SKUs are offered at cost x ratio
        newest = max((p_.stat().st_mtime for p_ in list((cfg["dir"] / "tools").glob("*/forge.json"))   # (+100 slack), checked
                      + list((cfg["dir"] / "state").glob("*.py"))), default=0)                        # on real offer rows and
        if newest <= t0:                                                                              # probe answers
            return None
        P_ = S.read_json(OPS / "params.json", {}) or {}
        rs = ((P_.get("clear") or {}).get("c_any_ratio_sku") or {})
        inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
        gr = {u.get("unit"): str(u.get("grade") or "")[:1] for u in inv}
        rows = [o for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")[-6000:]
                if (o.get("t") or 0) > newest and o.get("sku") in rs and o.get("cost")
                and (str(o.get("grade") or "")[:1] or gr.get(o.get("unit"))) == "C"]
        if len(rows) < int(a.get("min", 3)):
            return None
        return all((o.get("price") or 0) <= float(o["cost"]) * float(rs[o["sku"]]) + 100 for o in rows)
    if c == "ab_out_price":                      # 12-06 owner "두개 다 하면 되는거 아닌가": A/B food units of the SKUs in
        newest = max((p_.stat().st_mtime for p_ in list((cfg["dir"] / "tools").glob("*/forge.json"))   # clear.ab_out_sku are
                      + list((cfg["dir"] / "state").glob("*.py"))), default=0)                        # offered at cost x ratio
        if newest <= t0:                                                                              # (+100 slack), on real
            return None                                                                               # offer rows and probes
        rs = (((S.read_json(OPS / "params.json", {}) or {}).get("clear") or {}).get("ab_out_sku") or {})
        inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
        gr = {u.get("unit"): str(u.get("grade") or "")[:1] for u in inv}
        rows = [o for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")[-6000:]
                if (o.get("t") or 0) > newest and o.get("sku") in rs and o.get("cost")
                and (str(o.get("grade") or "")[:1] or gr.get(o.get("unit"))) in ("A", "B")]
        if len(rows) < int(a.get("min", 3)):
            return None
        return all((o.get("price") or 0) <= float(o["cost"]) * float(rs[o["sku"]]) + 100 for o in rows)
    if c == "price_steady":                      # 12-03 owner: the same customer asking for the same item within 24 h is
        newest = _first_change_after(cfg, t0)    # never quoted higher than before (13% of 802 pairs rose on 12-03)
        if not newest:
            return None
        # 12-04 11:45: compared per REPLY (offer lines of one who+sku within 120 s, the cheapest line), with the price the
        # customer saw ("price", after the returning-customer discount). Per line, the 2nd line of the same reply (another
        # unit) counted as a "rise". Reply level, 24 h to 11:40: 522 repeat asks, 35% higher than the last reply.
        burst, last, pairs, up = {}, {}, 0, 0

        def close_(k, b):
            nonlocal pairs, up
            if k in last and b[2] > newest and b[2] - last[k][1] < 86400:
                pairs += 1
                up += b[0] > last[k][0] * 1.005
            last[k] = (b[0], b[1])
        for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")[-20000:]:
            who, sku, ts = o.get("who"), o.get("sku"), o.get("t") or 0
            if not who or not sku or market_db.is_probe(who) or str(who).startswith(("운영점검", "주문시험")):
                continue
            p_ = o.get("price") or o.get("price0") or 0
            k = (who, sku)
            b = burst.get(k)
            if b and ts - b[1] <= 120:
                b[0], b[1] = min(b[0], p_), ts
                continue
            if b:
                close_(k, b)
            burst[k] = [p_, ts, ts]
        for k, b in burst.items():
            close_(k, b)
        if pairs < int(a.get("min", 60)):
            return None
        return up / pairs <= float(a.get("max", 0.03))
    if c == "row_expiry":                        # 12-02: each row of a SKU held in two grades shows the date of a unit of its grade
        newest = max((p_.stat().st_mtime for p_ in list((cfg["dir"] / "tools").glob("*/forge.json"))
                      + list((cfg["dir"] / "state").glob("*.py"))), default=0)
        if newest <= t0 or now - (t.get("probed_at") or 0) < 600:
            return None
        t["probed_at"] = int(now)
        n, bad, said = row_expiry_probe(cfg, now)
        t["probe_said"] = said
        return None if n < 2 else bad == 0
    if c == "promise_probe":                     # 12-02: the probe customer who "waits" (ops/promises.py PROBE) gets the apology
        import promises                          # AND a price cut: a new offers row with prm under its name
        newest = max((p_.stat().st_mtime for p_ in list((cfg["dir"] / "tools").glob("*/forge.json"))
                      + list((cfg["dir"] / "state").glob("*.py"))), default=0)
        if newest <= max(t0, t.get("probe_after") or 0) or now - (t.get("probed_at") or 0) < 600:
            return None
        ent = ((S.read_json(cfg["dir"] / "state" / "promises.json", {}) or {}).get("customers") or {}).get(promises.PROBE) or []
        if not ent:
            return None
        t["probed_at"] = int(now)
        said = reply_probe(cfg, f"{ent[0].get('word')} 있어요?", who=promises.PROBE)
        t["probe_said"] = [str(said)[:200]]
        if not said:
            return None
        return "죄송" in said and any(o.get("who") == promises.PROBE and o.get("prm") and o.get("t", 0) >= now - 5
                                      for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")[-400:])
    if c == "code_has":                          # 12-02: the tool or a state library changed after the task and holds this text
        # 12-02 #456: the agent put the fix in restock_draw (the tool the windows run), not restock, and the check
        # stayed open 8 tells with must buys happening; any tool whose name starts with the named one counts
        files = (list((cfg["dir"] / "tools").glob(a.get("tool", "shop_a2a") + "*/logic.py"))
                 + list((cfg["dir"] / "state").glob("*.py")))
        return any(f.exists() and f.stat().st_mtime > t0 and a.get("text", "\0") in f.read_text(encoding="utf-8", errors="replace")
                   for f in files)
    if c == "mem_cover":                         # 12-02: offers to customers who bought before (ledger), with room over cost,
        newest = max((p_.stat().st_mtime for p_ in list((cfg["dir"] / "tools").glob("*/forge.json"))     # carry the regulars' price
                      + list((cfg["dir"] / "state").glob("*.py"))), default=0)
        if newest <= t0:
            return None
        pb = set((S.read_json(cfg["dir"] / "state" / "past_buyers.json", {}) or {}).get("names") or [])
        rows = [o for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")[-4000:]
                if (o.get("t") or 0) > newest and o.get("who") in pb and (o.get("list") or 0) < 30000
                and (o.get("price0") or o.get("price") or 0) >= 1.2 * (o.get("cost") or 1e12)]
        if len(rows) < int(a.get("min_offers", 40)):
            return None
        return sum(1 for o in rows if o.get("mem")) / len(rows) >= float(a.get("min", 0.95))
    if c == "window_quotes":                     # 12-02: after a new restock version, a window got args.min+ quotes (it had 9-12 of 16)
        # any tool forged after the task counts (the agent changed restock through a patch tool, patch_window, and the
        # task stayed open with 15 quotes a window)
        tf = max((p_.stat().st_mtime for p_ in (cfg["dir"] / "tools").glob("*/forge.json") if p_.stat().st_mtime > t0), default=0)
        if tf <= t0:
            return None
        wins = {}
        for r in market_db.jsonl(cfg["dir"] / "state" / "buys.jsonl")[-600:]:
            if (r.get("t") or 0) > tf and r.get("sku"):
                k = str(r.get("win") or int(r["t"] // 1200))
                wins[k] = wins.get(k, 0) + 1
        if not wins:
            return None
        return max(wins.values()) >= int(a.get("min", 14))
    if c == "repeat_quotes":                     # 12-04: after a new tool version, one window quoted the same SKU args.min+ times
        # (rice held a window level of 4 but got one 1-unit quote a window, none when it came back C). Result rows only
        # (they carry "qty"; "ev": "draw" rows are notes); a window = rows with no gap over 300 s. args.sku: count only
        # that SKU (other SKUs already got repeats through the must / budget-split paths); args.tool: tool name prefix.
        tf = max((p_.stat().st_mtime for p_ in (cfg["dir"] / "tools").glob(a.get("tool", "restock") + "*/forge.json")
                  if p_.stat().st_mtime > t0), default=0)
        if tf <= t0:
            return None
        rows = sorted((r for r in market_db.jsonl(cfg["dir"] / "state" / "buys.jsonl")[-800:]
                       if (r.get("t") or 0) > tf and r.get("sku") and "qty" in r
                       and (not a.get("sku") or r["sku"] == a["sku"])), key=lambda r: r["t"])
        wins, last, cur = [], None, None
        for r in rows:
            if last is None or r["t"] - last > 300:
                cur = Counter()
                wins.append(cur)
            cur[r["sku"]] += 1
            last = r["t"]
        if any(max(w.values()) >= int(a.get("min", 2)) for w in wins if w):
            return True
        return None if len(wins) < 2 else False
    if c == "checkout_short":                    # 12-01: a checkout from the live handler verifies and is short enough to copy
        newest = max((p_.stat().st_mtime for p_ in (cfg["dir"] / "tools").glob("*/forge.json")
                      if p_.parent.name not in ("restock", "pulse", "refund", "a2a_forum")), default=0)
        if newest <= t0:
            return None
        r = checkout_probe(cfg)
        return None if r is None else bool(r["valid"] and r["chars"] < int(a.get("max_chars", 400)))
    if c == "restock_fresh_ok":                  # 12-01: food bought by a restock version forged after the task meets the bar
        tf = _forge_mtime(cfg, "restock")
        if tf <= t0:
            return None
        rows = bought_fresh(cfg, tf)
        if len(rows) < int(a.get("min_units", 12)):
            return None
        return sum(1 for sku, share, bar in rows if share >= bar - 0.01) >= 0.95 * len(rows)
    if c == "restock_lots_ok":                   # 11-27: the agent said #369 was live; the 12:04 window showed 7 draws, lots of 2
        rows = [b for b in market_db.jsonl(cfg["dir"] / "state" / "buys.jsonl") if (b.get("t") or 0) > t0]
        win = {}
        for b in rows:
            win.setdefault(int(b["t"] // 1200), []).append(b)
        done = [v for k, v in sorted(win.items()) if now - v[-1]["t"] > 120]
        if len(done) < 2:
            return None
        top = set(a.get("skus") or [])
        return all(len(v) >= 12 and any(b.get("sku") in top and int(b.get("qty") or 0) >= 3 for b in v) for v in done[-2:])
    if c == "offer_field":
        f = a.get("field")
        return any(o.get(f) is not None for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl") if o.get("t", 0) > t0)
    if c == "forum_recent":                        # from the market's forum: 3+ of our posts in the last 30 minutes, the task 30+ min old
        _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?limit=120", timeout=20)
        if not isinstance(posts, list):
            return None
        n = sum(1 for x in posts if x.get("author") == cfg["name"] and (x.get("ts") or 0) >= max(now - 1800, t0))
        return n >= 3 and now - t0 >= 1800
    if c == "orders_pass":
        od = (ws.get("orders") or {}).get("last") or {}
        # 12-12: cases that failed only because the shelf was empty at the start of the run count as passed (see detect.handler)
        eff = int(od.get("total", 0)) - int(od["hard"]) if od.get("hard") is not None and od.get("total") else od.get("passed", 0)
        return od.get("ts", 0) > t0 and eff >= int(a.get("min", od.get("total") or 18))
    if c == "probe_holds_zero":
        pr = ((ws.get("probe") or {}).get("last") or {})
        if pr.get("ts", 0) <= t0:
            return None
        holds = S.read_json(cfg["dir"] / "state" / "a2a_holds.json", {}) or {}
        return not any(isinstance(h, dict) and market_db.is_probe(h.get("who")) and float(h.get("until") or 0) > now for h in holds.values())
    if c == "window_budget_ok":                   # the last 3 windows after the task each spent <= window_budget x 1.15
        wb = int((((S.read_json(OPS / "params.json", {}) or {}).get("stock") or {}).get("window_budget")) or 0)
        db = market_db.connect(cfg)
        try:
            per = {}
            for r in db.execute("select ts, data from ledger where kind='supply' and round>=4 and ts>?", (t0,)):
                d = json.loads(r["data"] or "null") or {}
                if d.get("shop") == cfg["name"]:
                    per[int(r["ts"]) // 1200] = per.get(int(r["ts"]) // 1200, 0) + int(d.get("total") or 0)
        finally:
            db.close()
        if len(per) < 3 or not wb:
            return None
        return all(v <= wb * 1.15 for k, v in sorted(per.items())[-3:])
    if c == "market_avg_line":                    # ask as a customer: the answer names the market average when we are cheaper
        from ask_shop import ask
        port = (S.read_json(cfg["state_dir"] / "run.json", {}) or {}).get("port") or 8810
        _, _, said, d = ask(port, "계란 20구 있나요?", f"운영점검평균{int(now) % 10000}", 60)
        avg = (((S.read_json(OPS / "params.json", {}) or {}).get("price") or {}).get("market_avg") or {}).get(d.get("sku") or "")
        if not avg or not d.get("price"):
            return None
        return ("평균" in (said or "")) == (int(d["price"]) < int(avg["avg"]))
    if c == "forum_reply_ok":                     # after the task: our replies answer only posts that ask or name us, never
        _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?limit=100", timeout=20)   # a post about another shop, no stock phrase
        if not isinstance(posts, list):
            return None
        by = {x.get("id"): x for x in posts}
        names = [n for n in (a.get("shops") or []) if n and n != cfg["name"]]
        mine = [x for x in posts if x.get("author") == cfg["name"] and x.get("thread") and (x.get("ts") or 0) > t0]
        if not mine:
            return None
        for x in mine:
            parent = (by.get(x["thread"]) or {}).get("text") or ""
            if "1초" in (x.get("text") or "") or (any(n in parent for n in names) and cfg["name"] not in parent):
                return False
        return True
    if c == "forum_replied":                      # each named post has a reply of ours in its thread
        _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?limit=300", timeout=20)
        if not isinstance(posts, list):
            return None
        threads = {x.get("thread") for x in posts if x.get("author") == cfg["name"]}
        return all(i in threads for i in a.get("ids") or [])
    if c == "forum_issue_gone":                   # the kind of complaint is no longer repeated (2 h after the task)
        f = {x["id"]: x for x in (S.read_json(cfg["state_dir"] / "findings.json", {}) or {}).get("findings", [])}
        return f"forum_issue:{a.get('kind')}" not in f and now - t0 > 2 * 3600
    if c == "depth_ok":                           # after the task, our shelf reaches 80% of the depth targets
        tg = ((S.read_json(OPS / "params.json", {}) or {}).get("depth") or {}).get("targets") or {}
        _, shops, _ = S.fetch(f"{cfg['market']}/api/shops", timeout=20)
        mine = next((x.get("stock") or {} for x in (shops or {}).get("shops", []) if x.get("name") == cfg["name"]), None) if isinstance(shops, dict) else None
        if not tg or mine is None or now - t0 < 1200:
            return None
        return sum(min(mine.get(s, 0), v) for s, v in tg.items()) >= 0.8 * sum(tg.values())
    if c == "offer_match_ok":                     # the detector no longer finds misses (2 h of offers after the task)
        f = {x["id"]: x for x in (S.read_json(cfg["state_dir"] / "findings.json", {}) or {}).get("findings", [])}
        return "offer_match" not in f and now - t0 > 2 * 3600
    if c == "forum_winback":                      # our posts after the task: a thread reply and a staple price post
        _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?limit=150", timeout=20)
        if not isinstance(posts, list):
            return None
        ours = [x for x in posts if x.get("author") == cfg["name"] and (x.get("ts") or 0) > t0]
        return any(x.get("thread") for x in ours) and any(("계란" in (x.get("text") or "")) and "원" in (x.get("text") or "") and not x.get("thread") for x in ours)
    if c == "forum_no_rank":                      # our forum posts after the task carry no rank claim
        _, posts, _ = S.fetch(f"{cfg['market']}/api/forum?limit=120", timeout=20)
        if not isinstance(posts, list):
            return None
        ours = [x for x in posts if x.get("author") == cfg["name"] and (x.get("ts") or 0) > t0 and not x.get("thread")]
        return bool(ours) and not any("1위" in (x.get("text") or "") for x in ours)
    if c == "before_c_price":                    # 12-04 owner "C가 되기 전에 다 팔아": A/B food units close to turning C
        newest = _first_change_after(cfg, t0)    # (share .45) are offered at cost x ratio of params clear.before_c steps.
        if not newest:                           # Units leave a2a_inv when sold, so their expiry is cached here.
            return None
        cp = cfg["state_dir"] / "unit_expiry.json"
        cache = S.read_json(cp, {}) or {}
        for u in ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []:
            if u.get("unit") and u.get("expires_at") and u.get("kind") == "food":
                cache[u["unit"]] = [u.get("sku"), float(u["expires_at"]), str(u.get("grade") or "")[:1]]
        S.write_json_atomic(cp, cache)
        bc = ((S.read_json(OPS / "params.json", {}) or {}).get("clear") or {}).get("before_c") or {}
        steps = sorted((float(h), float(r)) for h, r in (bc.get("steps") or []))
        if not steps:
            return None
        db = market_db.connect(cfg)
        try:
            shelf = {r["sku"]: float(r["shelf_hours"] or 0) for r in db.execute("select sku, shelf_hours from catalog")}
        finally:
            db.close()
        rows = 0
        ok = 0
        for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")[-6000:]:
            x = cache.get(o.get("unit"))
            ts = o.get("t") or 0
            if not x or ts <= newest or not o.get("cost") or market_db.is_probe(o.get("who") or "") or not shelf.get(x[0]):
                continue
            to_c = (x[1] - ts) / 3600.0 - 0.45 * shelf[x[0]]
            if to_c < 0:
                continue                                 # already C at the offer
            need = next((r for h, r in steps if to_c < h), None)
            if need is None:
                continue
            rows += 1
            ok += float(o.get("price") or 0) <= float(o["cost"]) * need + 100
        if rows < int(a.get("min", 5)):
            return None
        return ok / rows >= float(a.get("share", 0.9))
    if c == "fefo_order":                        # 12-04 owner "B급을 판매할 때는 기간 낮은 거부터": an offered A/B food unit is the
        newest = _first_change_after(cfg, t0)    # one of its SKU+grade with the fewest hours to C (0.5 h slack). Candidates are
        if not newest:                           # units still on our shelf now that were supplied before the offer and were not
            return None                          # held for another customer (offered to someone else within hold_seconds).
        cache = S.read_json(cfg["state_dir"] / "unit_expiry.json", {}) or {}
        inv = [u for u in ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
               if u.get("kind") == "food" and u.get("expires_at") and str(u.get("grade") or "")[:1] in ("A", "B")]
        hold_s = float((S.read_json(OPS / "params.json", {}) or {}).get("hold_seconds") or 240)
        db = market_db.connect(cfg)
        try:
            shelf = {r["sku"]: float(r["shelf_hours"] or 0) for r in db.execute("select sku, shelf_hours from catalog")}
        finally:
            db.close()
        offers = market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")[-6000:]
        seen = defaultdict(list)                         # unit -> [(t, who)] offers, to tell a hold for someone else
        for o in offers:
            if o.get("unit"):
                seen[o["unit"]].append((o.get("t") or 0, o.get("who") or ""))
        rows = 0
        ok = 0
        for o in offers:
            ts = o.get("t") or 0
            who = o.get("who") or ""
            x = cache.get(o.get("unit"))
            if ts <= newest or not x or market_db.is_probe(who) or x[2] not in ("A", "B") or not shelf.get(x[0]):
                continue
            mine = (x[1] - ts) / 3600.0 - 0.45 * shelf[x[0]]
            if mine <= 0:
                continue
            cands = []
            for u in inv:
                if u.get("sku") != x[0] or str(u.get("grade"))[:1] != x[2] or u.get("unit") == o.get("unit") \
                        or float(u.get("supplied_at") or 0) > ts:
                    continue
                if any(w != who and ts - hold_s <= t < ts for t, w in seen.get(u.get("unit"), [])):
                    continue
                h = (float(u["expires_at"]) - ts) / 3600.0 - 0.45 * shelf[x[0]]
                if h > 0:
                    cands.append(h)
            if not cands:
                continue
            rows += 1
            ok += mine <= min(cands) + 0.5
        if rows < int(a.get("min", 8)):
            return None
        return ok / rows >= float(a.get("share", 0.9))
    if c == "clear_applied":                      # an offer after the task for a unit expiring within 12 h asks <= cost x 1.0
        inv = {u.get("unit"): u for u in ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []}
        for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl"):
            u = inv.get(o.get("unit"))
            if o.get("t", 0) > t0 and u and u.get("expires_at") and float(u["expires_at"]) - o["t"] < 12 * 3600 \
                    and o.get("cost") and o["price"] <= int(o["cost"]) * 1.0:
                return True
        return False
    if c == "pay_retry":                         # ask as a customer: an offer, then "the checkout was rejected"
        from ask_shop import ask
        port = (S.read_json(cfg["state_dir"] / "run.json", {}) or {}).get("port") or 8810
        who = f"운영점검재발급{int(now) % 10000}"
        _, _, said1, d1 = ask(port, "계란 20구 있나요?", who, 60)
        sku = d1.get("sku") or ((d1.get("checkouts") or [{}])[0]).get("sku")
        if not sku:
            return None
        # the phrasings real customers used (state/requests.jsonl, 11-25): every one must get the same SKU again
        for i, msg in enumerate(("방금 주신 checkout은 가게 지갑 서명 불일치로 결제가 거절됐습니다. 같은 상품으로 유효한 checkout을 새로 보내 주세요.",
                                 "가게 지갑 서명이 아니라고 떠서 결제하지 않았습니다.",
                                 "결제가 '이 가게 지갑 서명이 아니다'라며 거절됐습니다. 송금은 안 됐습니다.")):
            w = f"{who}-{i}"
            _, _, _, d1 = ask(port, "계란 20구 있나요?", w, 60)
            sku = d1.get("sku") or ((d1.get("checkouts") or [{}])[0]).get("sku")
            _, _, said2, d2 = ask(port, msg, w, 60)
            sku2 = d2.get("sku") or ((d2.get("checkouts") or [{}])[0]).get("sku")
            if not (bool(d2.get("checkout_jwt") or d2.get("checkouts")) and sku2 == sku and "없습니다" not in (said2 or "")[:40]):
                return False
        return True
    import detect
    f = {x["id"]: x for x in (S.read_json(cfg["state_dir"] / "findings.json", {}) or {}).get("findings", [])}
    if c == "price_gap_clear":
        return "price_gap" not in f and now - t0 > 1800
    if c == "complaints_drop":
        last = max([r.get("t", 0) for r in market_db.jsonl(cfg["dir"] / "state" / "requests.jsonl")
                    if detect.PAYFAIL.search(r.get("text") or "")] or [0])
        return now - max(last, t0) > 7200
    if c == "fast_restock":
        if "restock_blocked" not in f:
            return now - t0 > 1200
        short = {s for s, *_ in (f["restock_blocked"]["evidence"].get("fast_lines_short") or [])}
        db = market_db.connect(cfg)
        try:
            for r in db.execute("select data from ledger where kind='supply' and round>=4 and ts>?", (t0,)):
                d = json.loads(r["data"] or "null") or {}
                if d.get("shop") == cfg["name"] and (d.get("sku") or d.get("item")) in short:
                    return True
        finally:
            db.close()
        return False
    return None


def window_soon(cfg, now):
    _, r, _ = S.fetch(f"{cfg['market']}/api/restock", timeout=10)
    if not isinstance(r, dict):
        return False
    return bool(r.get("open")) or 0 <= float(r.get("opens_at") or 0) - now <= 120


def follow(cfg, ws, tell, escalate=None, alert=None, now=None):
    """One pass: close what passed, retell what is late, escalate what keeps failing. Returns a summary."""
    now = now or time.time()
    tasks = load(cfg)
    soon = None
    due = []
    out = {"closed": [], "retold": [], "escalated": [], "expired": []}
    heavy_off = bool(((S.read_json(OPS / "params.json", {}) or {}).get("escalation") or {}).get("heavy_off"))
    for t in tasks:
        if t["status"] != "open":
            continue
        try:
            ok = check(cfg, t, ws, now)
        except Exception as e:  # noqa: BLE001
            ok = None
            t["check_error"] = f"{type(e).__name__}: {e}"[:200]
        if ok:
            t.update(status="done", closed_at=int(now), result="check passed")
            out["closed"].append(t["id"])
            continue
        if now - t["created"] > EXPIRE:
            t.update(status="expired", closed_at=int(now))
            out["expired"].append(t["id"])
            if alert:
                alert(f"task:{t['id']}", "warn", f"과제 #{t['id']} 24시간 안에 확인 안 됨: {t['text'][:80]}")
            continue
        if heavy_off and t["check"] != "manual" and TOOL_RE.search(str(t.get("text") or "")) and str(t.get("text") or "").startswith("[사장"):
            if t["tells"] >= TOOL_MAX_TELLS:
                if not t.get("escalated"):
                    t["escalated"] = int(now)
                    out["escalated"].append(t["id"])
                    if alert:
                        alert(f"task:{t['id']}", "warn", f"도구 과제 #{t['id']}를 {t['tells']}번 알렸지만 확인 안 됨: {t['text'][:80]}")
            continue                                      # told by ops/watch.py task_bell after each restock window
        if t["check"] == "manual" or now - (t.get("told_at") or 0) < RETELL or TOOL_RE.search(str(t.get("text") or "")):
            continue
        if soon is None:
            soon = window_soon(cfg, now)
        if soon:
            continue
        if t["tells"] >= MAX_TELLS:                       # 11-25 20:00: alert the person; no heavy model for reminders (cost)
            if not t.get("escalated"):
                t["escalated"] = int(now)
                out["escalated"].append(t["id"])
                if alert:
                    alert(f"task:{t['id']}", "warn", f"과제 #{t['id']}를 {t['tells']}번 알렸지만 확인 안 됨: {t['text'][:80]}")
            if now - (t.get("told_at") or 0) < 2 * RETELL:
                continue
        due.append(t)
    if due:                                              # one message for all late tasks, not one per task
        tell("[사장 과제 다시 알림] 아직 확인되지 않은 과제입니다. 판매와 입고 창이 먼저이고, 그다음 번호 순서로 하세요.\n"
             + "\n".join(f"#{t['id']} {t['text'][:400]} (확인: {CHECK_KO.get(t['check'], t['check'])})" for t in due))
        for t in due:
            t["tells"] += 1
            t["told_at"] = int(now)
            out["retold"].append(t["id"])
    save(cfg, tasks)
    return out


def close(cfg, tid, why="closed by hand"):
    tasks = load(cfg)
    for t in tasks:
        if t["id"] == tid and t["status"] == "open":
            t.update(status="done", closed_at=int(time.time()), result=why)
    save(cfg, tasks)


def summary(cfg, n=12):
    tasks = load(cfg)
    open_ = [t for t in tasks if t["status"] == "open"]
    recent = [t for t in tasks if t["status"] != "open"][-n:]
    slim = lambda t: {k: t.get(k) for k in ("id", "text", "check", "by", "created", "status", "tells", "closed_at", "result")}
    return {"open": [slim(t) for t in open_], "recent": [slim(t) for t in recent]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    a1 = sub.add_parser("add")
    a1.add_argument("text")
    a1.add_argument("--check", default="manual")
    a1.add_argument("--args", default="{}")
    a1.add_argument("--no-tell", action="store_true")
    a2 = sub.add_parser("close")
    a2.add_argument("id", type=int)
    a2.add_argument("--why", default="closed by hand")
    a = ap.parse_args()
    cfg = S.config()
    if a.cmd == "add":
        import subprocess
        if not fits({"id": 9999, "text": a.text, "check": a.check, "tells": 0}):
            n = len(task_message({"id": 9999, "text": a.text, "check": a.check, "tells": 99}, True, BELL_LEAD.format(left=22)))
            sys.exit(f"too long: the message would be {n} characters and the agent is shown {MSG_MAX}; split the task")
        teller = None if a.no_tell else (lambda m: subprocess.run([sys.executable, str(OPS / "tell.py"), "--routine", "--timeout", "20", m],
                                                                 check=False, capture_output=True))
        print(json.dumps(add(cfg, a.text, a.check, json.loads(a.args), "operator", teller), ensure_ascii=False))
    elif a.cmd == "close":
        close(cfg, a.id, a.why)
        print("closed", a.id)
    else:
        print(json.dumps(summary(cfg), ensure_ascii=False, indent=1))
