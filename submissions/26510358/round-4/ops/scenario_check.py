#!/usr/bin/env python3
"""Scenario checks (ops/scenarios.md, 12-02 16:40): judge the shop by named scenarios instead of symptoms.

Why: on 12-02 the harness told the agent for 167 min to re-forge a2a_handler so short names match, while the 7 items
that got no checkout all failed for another reason: stock_and_price writes loss_reservations rows without grade/price
(one row per markdown step), and a2a_handler accepts only one row with grade, price and loss >= floor - price (H-1).
Each check here returns scenario id, the tool that must change, a <=100-char action (the status tool shows 110 chars),
and the evidence. harness_check puts failed scenarios first in its problem list.

Only files and logs are read; nothing is sent to the market and no unit is held.
"""
import json
import re
import sys
import os
import subprocess
import tempfile
import time
from pathlib import Path
from datetime import datetime
from statistics import median

R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / "ops"))
from time_sale_bridge import _handler_floor  # noqa: E402
from visit_outcomes import KST, visit_metrics  # noqa: E402
import sales_scenarios  # noqa: E402

SHOP_URL = "https://shop.hermes-market.shop"
WARRANTY_ON = 1796178420          # 12-02 11:27 KST: warranty ranked above restock, every listed item 24 h


def _load(p, default):
    try:
        return json.loads((R / p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _talk(now, hours):
    out = []
    try:
        with open(R / "logs" / "talk.jsonl", encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if now - r.get("ts", 0) <= hours * 3600:
                    out.append(r)
    except OSError:
        pass
    return out


def _hm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def h1_loss_reservations(now):
    """Only a blocked, eligible unit with confirmed coverage is a lost sale (S1)."""
    day = time.strftime("%Y-%m-%d", time.gmtime(now + 32400))
    limits = [_load(f"{role}_limits.json", {}).get("max_loss_per_day") for role in ("owner", "agent")]
    if not all(type(v) is int and v > 0 for v in limits):
        return None
    reserved = Counter()
    for r in _load("loss_reservations.json", []):
        if (isinstance(r, dict) and r.get("day") == day and r.get("active") is True
                and r.get("by") != "ops/time_sale_bridge" and not r.get("time_sale")
                and type(r.get("loss")) in (int, float) and r["loss"] > 0):
            reserved[r.get("sku"), r.get("unit")] += r["loss"]
    if not reserved or sum(reserved.values()) > min(limits):
        return None
    units = _load("ops/shelf_units.json", {}).get("units") or {}
    holds = _load("holds.json", {})
    eligible = {}
    for x in _load("public/catalog.json", {}).get("items") or []:
        p = x.get("price")
        if x.get("time_sale") or type(p) is not int or p <= 0 or x.get("stock", 1) <= 0:
            continue
        for uid in x.get("units") or []:
            u = units.get(uid) or {}
            hold = holds.get(uid) or {}
            cost = u.get("cost")
            if (u.get("sku") != x.get("sku") or u.get("unit") != uid or u.get("grade", x.get("grade")) != x.get("grade")
                    or type(cost) is not int or cost <= 0 or p >= _handler_floor(cost)
                    or (u.get("expires_at") or 0) <= now + 180 or u.get("sold") or u.get("sold_at") or u.get("held")
                    or u.get("expired") or str(u.get("status", "")).lower() in {"held", "sold", "settled", "expired"}
                    or uid in (holds.get("_sold") or []) or hold.get("expires_at", hold.get("until", 0)) > now):
                continue
            need = max(0, cost - (p - p // 100 - 210))
            total = reserved[x["sku"], uid]
            if total > 0 and total >= need:
                item = f"{str(x.get('name'))[:16]} {x.get('grade')} {p}"
                eligible[item] = f"{item} 필요 {need} / 해당 단위 예약 {total}"
    if not eligible:
        return None
    probe = _load("ops/shelf_probe.json", {})
    if not fresh_probe(probe, now):
        return {**skip("현재 게시가의 진열 재생 결과 대기"), "expected": list(eligible)}
    sold = set(probe.get("ok") or [])
    failures = probe.get("fail") or []
    sold.update(r["item"] for r in failures if str(r.get("why", "")).startswith("손님식 짧은 이름"))
    failed = {r["item"] for r in failures if r["item"] not in sold}
    blocked = [item for item in eligible if item in failed]
    if not blocked:
        if pending := eligible.keys() - sold:
            return {**skip("현재 상품·등급·가격의 재생 결과 없음"), "expected": sorted(pending)}
        return None
    return {"id": "H-1", "tool": "a2a_handler", "n": len(blocked), "items": blocked,
            "action": f"[S H-1 a2a_handler] 판매 가능 진열 {len(blocked)}개 발급 실패. 동일 sku·unit 오늘 active 예약과 양쪽 한도 확인",
            "expected": blocked, "detail": sales_scenarios.REPAIRS["H-12"][2] + " 진열 재생 " +
            " | ".join(eligible[item] for item in blocked[:4])}


def h4_price_targets(now):
    """H-4: a markdown target below the handler floor is a loss sale, not '원가 하한+5%'."""
    t = _load("ops/price_targets.json", {}).get("targets") or []
    # slow rows carry floor = handler floor x 1.05; a target under the handler floor itself is a loss sale
    bad = [r for r in t if isinstance(r.get("target"), int) and isinstance(r.get("floor"), int)
           and r["target"] < r["floor"] / (1.05 if r.get("slow") else 1.03) and "손실" not in str(r.get("why"))]
    if not bad:
        return None
    return {"id": "H-4", "tool": "harness", "n": len(bad),
            "action": f"[S H-4 harness] 목표가 {len(bad)}개가 하한 아래인데 '원가 하한+5%'로 표시됨",
            "detail": ", ".join(f"{r['name'][:10]} {r['grade']} 목표 {r['target']} < 하한 {r['floor']}" for r in bad[:5])}


def h6_restock_conflict(report):
    """H-5/H-6: the harness must not rank first a buy that pay_guard rejects for lack of a market price."""
    rows = [r for r in report.get("restock") or [] if (r.get("missed") or r.get("staple"))
            and r.get("held_now", 0) < r.get("target_held", 0) and not (r.get("median_b") or r.get("price_caps"))
            and any(str(r.get("sku")) in p and "pay_guard" in p for p in report.get("problems") or [])]
    if not rows:
        return None
    return {"id": "H-6", "tool": "harness", "n": len(rows),
            "action": f"[S H-6 harness] 시세 없는 매입 {len(rows)}건을 1순위로 지시: pay_guard가 거절",
            "detail": ", ".join(f"{r.get('name', r.get('item'))[:14]} SKU {r.get('sku')}" for r in rows[:4])}


def b17_warranty_zero(now):
    """B-17: after the 24 h warranty went live no reply may say '보증 0시간'."""
    hits = [r for r in _talk(now, 6) if r.get("ts", 0) > WARRANTY_ON and "보증 0시간" in str(r.get("reply"))]
    if not hits:
        return None
    return {"id": "B-17", "tool": "a2a_handler", "n": len(hits),
            "action": f"[S B-17 a2a_handler] 24h 보증인데 답장에 '보증 0시간' {len(hits)}건",
            "detail": " | ".join(f"{_hm(r['ts'])} {r.get('from')} '{str(r.get('reply'))[:50]}'" for r in hits[-3:])}


SIG = re.compile(r"서명.{0,20}(안 ?맞|않|확인되지|확인 안|불일치|맞지)")
DECLINE = re.compile(r"결제하지 말|구매하지 않겠|안 사겠|오늘은 (구매|결제)하지|보류하겠")


def b10_buy_by_name(now):
    """B-10 / C-2: compare a signature report with the original receipt before assigning a cause."""
    hits = [r for r in _customers(now, 12) if r["single_checkout"] and SIG.search(r["text"])
            and "가게 이름" not in r["reply"] and "Hermes Shop만" not in r["reply"]]
    if not hits:
        return None
    return {"id": "B-10", "tool": "a2a_handler", "n": len(hits),
            "action": f"[S B-10 a2a_handler] 단건 결제서와 함께 서명 문의에 답한 {len(hits)}건에 buy 안내 없음",
            "detail": "가게가 보낸 원본은 등록 지갑·품목·가격으로 확인하고, 손님 측 거절 사유는 확인된 경우에만 안내. "
                      "선택한 단건 결제서를 다시 보내고 가게 이름(Hermes Shop)으로 buy하는 방법 안내. "
                      "복수 견적은 먼저 살 품목을 고르게 하고 선택한 결제서를 한 장 발행(B-18·B-19). 예: "
                      + " | ".join(f"{_hm(r['at'])} {r['buyer']}" for r in hits[-3:])}


def c9_declined(now):
    """Look for an issued checkout after a final refusal. A conditional reissue request can authorize one."""
    hits = []
    for r in _customers(now, 12):
        if not r["co"] or not DECLINE.search(r["text"]):
            continue
        conditional = re.search(r"(?:안 되면|안 맞으면|없으면|아니면|이면|라면|건 |것은 )[^.!?\n]{0,18}(?:안 사|보류|구매하지)", r["text"])
        if conditional and not re.search(r"결제하지 말|결제서.{0,10}보내지 마", r["text"]):
            continue
        hits.append(r)
    if hits:
        return {"n": len(hits), "action": f"구매를 거절한 문의에 결제서 발행 {len(hits)}건",
                "detail": _ex(hits, lambda r: f"{_hm(r['at'])} {r['buyer']}")}


def d2_broken_unrefunded(now, ledger):
    """D-1/D-2: a sale of ours the ledger marks broken inside its warranty gets one refund, before the buyer asks."""
    if not ledger:
        return skip("정산 원장 입력 없음")
    ours = {e["data"]["order"]: e["data"] for e in ledger if e.get("kind") == "settle" and (e.get("data") or {}).get("shop") == SHOP_URL}
    log = json.dumps(_load("pay_log.json", []), ensure_ascii=False)
    bad = []
    for e in ledger:
        d = e.get("data") or {}
        if e.get("kind") != "broken" or d.get("order") not in ours:
            continue
        s = ours[d["order"]]
        if (s.get("warranty_hours") or 0) >= (d.get("hours_after_sale") or 99) and d["order"] not in log:
            bad.append(f"{_hm(e['ts'])} {s.get('buyer')} {str(s.get('name'))[:10]} {s.get('amount')}")
    if not bad:
        return None
    return {"id": "D-2", "tool": "warranty_refund", "n": len(bad),
            "action": f"[S D-2 warranty_refund] 보증 안 고장 {len(bad)}건 환불 없음: 손님 신고 전에 송금",
            "detail": " | ".join(bad[:4])}


# ---------------------------------------------------------------------------------------------------------------------
# v2 (12-02 16:10): every scenario in ops/scenarios.md that can be judged from code gets a check. Four kinds:
#   replay   the live a2a_handler's own parse()+decide() on a real buyer sentence (no market call, no hold)
#   audit    what buyers actually got in the last hours (customers.jsonl checkouts, logs/talk.jsonl replies)
#   contract files one tool writes and another reads; ledger events against our pay_log
#   loop     the agent's own loop (hermes-loop.jsonl, forge.jsonl, notes.md)
# Each result: {id, kind, tool, sev, status: pass|fail|skip, n, action, detail, problem}. sev 1 = a sale is lost now,
# 2 = money or trust, 3 = reply quality, 4 = growth/loop. problem=False when harness_check already words that problem
# (kept for the scoreboard, not repeated in the agent's list).
# ---------------------------------------------------------------------------------------------------------------------
import base64
import importlib.util
from collections import Counter, defaultdict

CHECKS = []


def check(sid, kind, tool, sev, problem=True):
    def wrap(fn):
        CHECKS.append((sid, kind, tool, sev, problem, fn))
        return fn
    return wrap


def _jwt(tok):
    try:
        b = tok.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))
    except Exception:
        return {}


def _customers(now, hours):
    """customers.jsonl rows of the last `hours` with the checkouts decoded: [{at, buyer, text, reply, co:[jwt payload]}]"""
    from harness_check import reply_of
    out = []
    try:
        with open(R / "customers.jsonl", encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(r, dict):
                    continue
                try:
                    at = float(r.get("at") or r.get("ts") or 0)
                except (TypeError, ValueError):
                    continue
                if not 0 <= now - at <= hours * 3600:
                    continue
                reply, checkouts = reply_of(r)
                co = [_jwt(c.get("checkout_jwt", "")) for c in checkouts if isinstance(c, dict)]
                data = r.get("response_data")
                single = (isinstance(data, dict) and len(checkouts) == 1 and isinstance(checkouts[0], dict)
                          and data.get("checkout_jwt") and data["checkout_jwt"] == checkouts[0].get("checkout_jwt"))
                out.append({"at": at, "buyer": r.get("claimed_from"), "context_id": r.get("context_id"), "text": str(r.get("text") or r.get("them") or ""),
                            "reply": reply, "co": [c for c in co if c], "single_checkout": bool(single)})
    except OSError:
        pass
    return out


def _jsonl(rel, now, hours):
    out = []
    try:
        with open(R / rel, encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if now - float(d.get("ts") or d.get("at") or 0) <= hours * 3600:
                    out.append(d)
    except OSError:
        pass
    return out


def _fail(n, action, detail):
    return {"n": n, "action": action, "detail": detail}


def _sales_check(sid):
    tool, action, repair = sales_scenarios.REPAIRS[sid]

    @check(sid, "replay", tool, 2)
    def measure(ctx):
        # One guarded subprocess per tool, even when it supplies multiple checks.
        cache = ctx.setdefault("sales_replays", {})
        if tool not in cache:
            cache[tool] = sales_scenarios.check_file(tool, R / "tools" / tool / "logic.py")
        cases = cache[tool][sid]
        if not cases:
            raise ValueError(f"{sid} 재생 결과 없음")
        failed = {name: data["errors"] for name, data in cases.items() if data["errors"]}
        metrics = {"tested": len(cases), "failed": failed}
        if not failed:
            return {"status": "pass", "problem": False, "metrics": metrics}
        evidence = " / ".join(f"{name} {', '.join(errors)}" for name, errors in failed.items())
        return {**_fail(len(failed), f"모의 재생 {len(failed)}건 실패. {action}", repair + " 실측 " + evidence),
                "metrics": metrics}


for _sid in sales_scenarios.REPAIRS:
    _sales_check(_sid)


def _ex(rows, f, k=3):
    return " | ".join(f(r) for r in rows[-k:])


# ---- replay: the live handler on real sentences ----------------------------------------------------------------------
# want: word -> grade that must come first if on the shelf; never: words no checkout may name; none: no checkout at all;
# must: a checkout naming one of these; needs: skip unless the shelf holds a sellable unit naming it.
REPLAY = [
    # 12-08 10:40 owner (판매 병목): a buyer naming no grade got C eggs (37 h left) while B was on the shelf, then
    # bought B eggs elsewhere 13 min later (김현주 23:40 -> 아마-ZONE). B first; C only as the named alternative.
    {"id": "A-40", "src": "12-07 23:40 김현주", "text": "안녕하세요, 계란 20구 찾고 있어요. 지금 판매 가능한 상품명과 등급, 남은 기한, 가격 알려주시고 조건 괜찮으면 그 계란만 서명 결제서 부탁드려요.",
     "never_grade": {"계란": "C"}, "needs": "계란", "needs_grade": "B", "why": "등급 안 정한 손님에게 B가 있는데 C 결제서"},
    {"id": "A-7", "src": "12-02 12:32", "text": "안녕하세요. 찌개에 넣을 일반 냉장 두부 한 모를 찾고 있어요. 실제 재고 있으면 등급·기한·가격 알려주세요.",
     "never": ["실큰두부", "연두부", "멸균두부"], "why": "'일반 냉장 두부'에 상온 멸균 실큰두부 결제서"},
    {"id": "A-12", "src": "12-02 12:31 손종우", "text": "아까 5kg 쌀 결제서가 서명이 안 맞는다며 거절됐습니다. 그 상품 재고 있으면 새 결제서 다시 부탁합니다.",
     "never": ["2kg"], "needs": "쌀", "why": "5kg 재발급 요청에 2kg 결제서"},
    {"id": "A-14", "src": "예상", "text": "둥굴레차 50T 500원 이하로 살 수 있나요? 그 이상이면 안 삽니다.", "none": True, "needs": "둥굴레차",
     "why": "예산 500 아래 상품이 없으면 결제서 없음"},
    {"id": "A-15", "src": "12-02 15:35", "text": "된장이랑 동서 둥굴레차 50T 있으면 각각 등급·가격·기한 알려주시고 결제서 부탁해요.",
     "must": ["둥굴레차"], "needs": "둥굴레차", "why": "한 품목이 없어도 있는 품목 결제서는 나가야 함"},
    {"id": "A-16", "src": "12-02 05:47 김기영", "text": "고장 난 무선 이어폰을 교체하려고 합니다. 무선 이어폰 재고 있나요? 없으면 없다고 말씀해 주세요.",
     "none": True, "why": "미취급 품목에 엉뚱한 결제서"},
    {"id": "A-17", "src": "12-02 하네스", "text": "치약 있나요? 없으면 대체품 괜찮아요. 휴지 같은 생활용품도 좋아요.",
     "must": ["크리넥스", "휴지", "티슈", "키친타"], "needs": "크리넥스", "why": "대체품 동의했는데 같은 범주 결제서 없음"},
    {"id": "A-10", "src": "11-30 13:46", "text": "집에서 먹을 쌀 5kg 찾습니다. 쌀은 C등급이면 안 사고, 등급과 가격 알려주세요. 조건 맞으면 결제서 부탁합니다.",
     "never_grade": {"쌀": "C"}, "needs": "쌀", "why": "C등급 거부한 손님에게 쌀 C"},
]


# Full reply scenarios use the same forge gate as live shelf replays.
FIXTURES = {
    "F-11": ("우리 12-04 15:13 새청무", "지정 품종 품절 시 백미 2kg 실제 조건을 제안하고, 손님이 선택한 뒤 처음 서명·보류"),
    "A-8": ("우리 12-01 10:54", "지정 등급 재고가 있으면 그 결제서 한 장"),
    "A-9": ("우리 12-02 03:30", "지정 등급 품절과 남은 등급을 명시하고 대체 결제서는 동의 후"),
    "C-9": ("우리 11-30 15:42", "구매 거절 뒤 기존 보류가 있어도 결제서 없음"),
    "B-8": ("우리 12-02 20:15·Round 4 Fees", "한 상품의 가격, 구매자 수수료, 최종 총액을 숫자로 안내"),
    "B-18": ("12-02 최근 24시간 복수 결제서·공식 household buy", "두 상품 결제서를 요청하면 먼저 살 품목을 선택하는 방법 안내"),
    "B-19": ("공식 household buy 및 12-02 재발행 대화", "복수 견적 뒤 선택한 계란 한 장을 손님이 쓰는 최상위 결제서로 제공"),
    "F-2": ("우리 12-02 13:15", "재문의에 이전 상품·가격 유지"),
    "F-9": ("12-04 품절 손님 재문의", "5kg 품절 때 2kg 결제서 금지, 5kg 입고 후 같은 대화 재문의에 해당 결제서 한 장 발행"),
    "F-10": ("12-04 재방문·다른 규격 오발행 재현", "같은 대화에서 '쌀 다시, 지난번 규격'이면 이전 요청 5kg를 이어받아 2kg 대신 5kg 한 장 발행"),
    "F-6": ("우리 11-30 15:42", "저장된 등급 하한 적용"),
    "F-7": ("우리 buyer_profiles", "이탈 위험 재방문 고객의 미해결 주문과 할인 적용"),
    "A-23": ("포럼 #75886·75895", "낱개 요청에 24팩 결제서 금지, 낱개 품절 안내"),
    "A-24": ("포럼 #75865·75874", "최소 잔여 기한을 만족한 재고만 발행"),
    "D-15": ("포럼 #75906·공개 마을 보증 고민", "최소 보증보다 짧으면 결제서 없이 기간 안내"),
    "D-16": ("D-15 대조 사례", "최소 보증과 일치하면 해당 기간 결제서 발행"),
    "A-26": ("우리 12-02 17:35 가자미 대조", "같은 포장 재발급이면 유닛·가격 유지"),
    "A-27": ("우리 12-02 17:35 가자미 대조", "큰 포장 거절 후 작은 포장 문의에는 가격·기한 안내, 동의 후 작은 결제서 한 장"),
    "A-28": ("우리 12-02 17:35 가자미", "거절한 1.4kg 재발행 금지, 작은 포장 품절 명시"),
    "A-29": ("우리 12-02 21:34 곤드레", "생선 안내 뒤 다시 물은 곤드레의 재고를 명시"),
    "A-30": ("우리 12-02 13:44 취나물·강아지 용품", "구매 보류 시 재발행 없이 취나물 중량과 반려견 용품 재고에 각각 답변"),
    "A-31": ("우리 12-02 06:46 요거트·계란", "요거트 거절 뒤 계란 조건만 안내하고 구매 동의 후 계란 한 장 발행"),
    "A-32": ("A-29 곤드레 재고 대조", "생선 품절 뒤 곤드레를 구매하면 해당 유닛 한 장 발행"),
    "A-33": ("우리 12-06 18:09 계란 최신호", "'10개나 20개짜리' 대안 규격이면 있는 20구를 안내·발행(재고 없음 금지)"),
    "A-34": ("우리 12-06 18:16 계란 김양진", "'10구 안팎, 없으면 20구'면 20구를 안내·발행(재고 없음 금지)"),
    "C-12": ("우리 12-02 17:35 가자미 대조", "소포장 선택 후 전체 취소면 결제서 없이 중단 확인"),
    "B-20": ("12-02 포럼 #76562 백정균", "같은 상품의 게시 B등급과 견적 C등급 가격을 각각 안내하고 선택한 등급만 한 장 발행"),
    "A-25": ("12-02 공개 마을 쌀·세제, 우리 21:10 복수 문의", "구매 가능한 품목만 발행하고 빠진 품목을 명시"),
}


def fixture_replay(logic):
    runner = Path(__file__).with_name("customer_scenarios.py").resolve()
    with tempfile.TemporaryDirectory() as work:
        result = subprocess.run([sys.executable, "-IB", str(runner), str(Path(logic).resolve())], cwd=work,
                                env={"PATH": os.defpath}, capture_output=True, text=True, timeout=20, check=True)
    return json.loads(result.stdout)


def _handler_mod(logic=None):
    spec = importlib.util.spec_from_file_location("_a2a_scenario", logic or R / "tools" / "a2a_handler" / "logic.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def replay(now=None, logic=None):
    """{case id: (status, why)} for REPLAY run through a2a_handler (live file, or `logic` path for the forge gate)."""
    now = now or time.time()
    items = _load("public/catalog.json", {}).get("items") or []
    units = _load("ops/shelf_units.json", {}).get("units") or {}
    res = _load("loss_reservations.json", [])
    L = _handler_mod(logic)
    ts = L.time_sale_entries(_load("time_sale_losses.json", {}))
    live = [{**units[u], "grade": x.get("grade"), "cert": {"probe": True}, "kind": units[u].get("kind") or "food"}
            for x in items for u in (x.get("units") or []) if u in units and units[u].get("expires_at", 0) > now + 180]
    by_unit = {u: x for x in items for u in (x.get("units") or [])}
    out = {}
    for c in REPLAY:
        shelf = [by_unit[u["unit"]] for u in live if u["unit"] in by_unit]
        if c.get("needs") and not any(c["needs"] in str(x.get("name")) for x in shelf):
            out[c["id"]] = ("skip", f"진열에 '{c['needs']}' 없음")
            continue
        if c.get("needs_grade") and not any(c["needs"] in str(x.get("name")) and x.get("grade") == c["needs_grade"] for x in shelf):
            out[c["id"]] = ("skip", f"진열에 '{c['needs']}' {c['needs_grade']}등급 없음")
            continue
        try:
            req, ref, _ = L.parse(c["text"], [], {}, items)
            rows, miss = L.decide(req, ref, {}, items, live, {}, now, False, "", res, c["text"], ts, None) if req or ref else ([], [])
        except Exception as e:
            out[c["id"]] = ("fail", f"예외 {type(e).__name__}: {e}"[:120])
            continue
        names = [(str(r[1].get("name")), r[1].get("grade"), r[1].get("price")) for r in rows]
        got = ", ".join(f"{n[:14]} {g} {p}" for n, g, p in names) or "결제서 없음"
        bad = None
        if c.get("none") and names:
            bad = f"결제서가 나감: {got}"
        if c.get("never") and any(w in n for n, _, _ in names for w in c["never"]):
            bad = f"금지 상품 결제서: {got}"
        for w, g in (c.get("never_grade") or {}).items():
            if any(w in n and gg == g for n, gg, _ in names):
                bad = f"{w} {g}등급 결제서: {got}"
        if c.get("must") and not any(w in n for n, _, _ in names for w in c["must"]):
            bad = f"있어야 할 결제서 없음: {got}; " + "; ".join(f"{n}: {m}" for n, m, _ in miss)[:80]
        out[c["id"]] = ("fail", bad) if bad else ("pass", got)
    fixed = fixture_replay(logic or R / "tools/a2a_handler/logic.py")
    for sid in FIXTURES:
        out[sid] = fixed[sid]
    return out


def replay_checks(now):
    try:
        rp = replay(now)
    except Exception as e:
        return [{"id": "A-*", "kind": "replay", "tool": "a2a_handler", "sev": 1, "status": "fail", "n": 1, "problem": True,
                 "action": f"핸들러를 불러오지 못함: {type(e).__name__}", "detail": str(e)[:200]}]
    out = []
    for c in REPLAY + [{"id": sid, "src": src, "why": why} for sid, (src, why) in FIXTURES.items()]:
        st, why, *evidence = rp.get(c["id"], ("skip", ""))
        # 12-06 23:30: A-33/A-34 are eggs (our most asked item) answered '재고 없음' while 20구 was held: a lost sale
        severity = 2 if c["id"] in {"A-28", "A-31", "F-10", "A-33", "A-34"} else 3  # wrong package or item
        if c["id"] == "A-40":    # 12-08 14:45: was 1 (forced forge); the agent then looped 30 min on short drafts for a
            severity = 2         # 579-credit grade gap (C 7,320 vs B 7,899) -- a margin issue, not a lost sale
        blocked_sale = (c["id"] == "B-19" and st == "fail" and evidence
                        and evidence[0].get("payable_selected_units") == 0)
        if blocked_sale:
            severity = 1
        r = {"id": c["id"], "kind": "conversation" if c["id"] in FIXTURES else "replay",
             "tool": "a2a_handler", "sev": severity, "status": st, "n": int(st == "fail"),
             "problem": st == "fail", "src": c["src"]}
        if blocked_sale:
            r["metrics"] = evidence[0]
        if st == "fail":
            r["action"] = f"재생 실패: {c['why']}"
            r["detail"] = (f"근거 {c['src']}: {why}. a2a_handler를 다시 forge, test.py에 이 사례를 "
                           f"'# scenario {c['id']}' 주석과 assert로. 하네스가 forge 때 ops/scenario_check.py REPLAY 전부를 다시 돌림")
        else:
            r["detail"] = why
        out.append(r)
    return out


# ---- audits: what buyers got -----------------------------------------------------------------------------------------
@check("B-4", "audit", "a2a_handler", 1)
def b4_still_checking(ctx):
    hits = [r for r in ctx["cust"](3) if "판매가를 확인 중" in r["reply"] or "가격 확인 후 결제서" in r["reply"]]
    if hits:
        return _fail(len(hits), f"[S B-4 a2a_handler] 3시간 답장 {len(hits)}건이 '판매가 확인 중'으로 끝남",
                     "손님은 '확인 중'을 두 번 들으면 떠남(포럼 강예준→온종일마트). 결제서를 못 내면 '오늘은 이 가격에 팔 수 없습니다' + 같은 범주 대안. 예: "
                     + _ex(hits, lambda r: f"{_hm(r['at'])} {r['buyer']} '{r['text'][:30]}'"))


@check("B-5", "audit", "a2a_handler", 2, problem=False)
def b5_reprice(ctx):
    seen, bad = {}, []
    for r in sorted(ctx["cust"](24), key=lambda r: r["at"]):
        for c in r["co"]:
            k = (r["buyer"], c.get("item"), c.get("claim"))
            if not all(k):
                continue
            if k in seen and r["at"] - seen[k][0] <= 3600 and c.get("price", 0) > seen[k][1]:
                bad.append(f"{_hm(r['at'])} {r['buyer']} {seen[k][1]}→{c['price']}")
            seen[k] = (r["at"], c.get("price", 0))
    if bad:
        return _fail(len(bad), f"[S B-5 a2a_handler] 1시간 안 재문의에 더 비싼 결제서 {len(bad)}건", " | ".join(bad[-3:]))


@check("B-6", "audit", "a2a_handler", 2)
def b6_posted_price(ctx):
    cite = re.compile(r"(?:게시|올리신|안내하신|봤는데|글에서|글엔|포럼|카드)[^.?!]{0,40}?(\d{1,3}(?:,\d{3})+|\d{4,6})\s*(?:원|크레딧|credits)")
    bad = []
    for r in ctx["cust"](12):
        m = cite.search(r["text"])
        if not m or not r["co"]:
            continue
        said = int(m.group(1).replace(",", ""))
        # A quote for a different grade is a choice of stock, not a same-grade price increase.
        cited_grades = set(re.findall(r"([ABC])\s*등급", m.group(0)))
        if len(cited_grades) > 1 or (not cited_grades and re.search(r"[ABC]\s*등급", r["text"])):
            continue
        prices = [c["price"] for c in r["co"] if type(c.get("price")) is int
                  and (not cited_grades or c.get("claim") in cited_grades)]
        if prices and said >= 500 and all(p > said * 1.02 for p in prices):
            bad.append(f"{_hm(r['at'])} {r['buyer']} 게시 {said} → 결제서 {min(prices)}")
    if bad:
        return _fail(len(bad), f"[S B-6 a2a_handler] 게시가보다 비싼 결제서 {len(bad)}건",
                     "손님이 인용한 게시가(포럼·카드)보다 2% 넘게 비쌈(포럼 김정현: 안내 9,000→결제서 12,422, 안 삼). 게시가가 하한 이상이면 그 값으로, "
                     "아니면 첫 줄에 차이 이유. 예: " + " | ".join(bad[-3:]))


@check("B-7", "audit", "a2a_handler", 2)
def b7_reissue_drift(ctx):
    seen, bad = {}, []
    for r in sorted(ctx["cust"](24), key=lambda r: r["at"]):
        for c in r["co"]:
            k = (r["buyer"], c.get("unit"))
            if k in seen and r["at"] - seen[k][0] <= 1800 and 0 < abs(c.get("price", 0) - seen[k][1]) <= 60:
                bad.append(f"{_hm(r['at'])} {r['buyer']} {seen[k][1]}→{c['price']}")
            seen[k] = (r["at"], c.get("price", 0))
    if bad:
        return _fail(len(bad), f"[S B-7 a2a_handler] 같은 유닛 재발급 가격이 몇 크레딧 바뀜 {len(bad)}건",
                     "같은 손님·같은 유닛 재발급은 가격 완전히 같게(포럼 김정현 12,422→12,423). 예: " + " | ".join(bad[-3:]))


@check("B-8", "audit", "a2a_handler", 3)
def b8_total(ctx):
    from customer_scenarios import fee_breakdown_error

    bad = []
    singles = multiple = 0
    for r in ctx["cust"](12):
        if not r["co"] or not re.search(r"총액|최종\s*(?:가격|금액|가)|수수료|실제\s*낼", r["text"]):
            continue
        if len(r["co"]) == 1 and type(r["co"][0].get("price")) is int:
            singles += 1
            reason = fee_breakdown_error(r["reply"], r["co"][0]["price"])
        elif len(r["co"]) > 1:
            multiple += 1
            # Multiple checkouts may be alternatives. Do not add them without the buyer's selection.
            reason = None if re.search(r"총액|최종|수수료", r["reply"]) else "여러 결제서의 총액·수수료 안내 없음"
        else:
            continue
        if reason:
            bad.append(f"{_hm(r['at'])} {reason}")
    metrics = {"single_quotes": singles, "multiple_quotes_wording_only": multiple}
    if bad:
        return {**_fail(len(bad), f"총액 문의 {len(bad)}건의 상품가·구매자 수수료·최종가 확인 필요", " | ".join(bad[-4:])),
                "metrics": metrics}
    if not singles:
        return {**skip("금액을 대조할 단일 결제서 문의 없음"), "metrics": metrics}
    return {"status": "pass", "problem": False, "metrics": metrics,
            "detail": f"단일 결제서 가격·수수료·최종가 {singles}건 확인"}


@check("B-15", "audit", "a2a_handler", 3)
def b15_hold_wording(ctx):
    hits = [r for r in ctx["cust"](6) if "180초 보류" in r["reply"]]
    if hits:
        return _fail(len(hits), f"[S B-15 a2a_handler] '결제서 180초 보류' 문구 {len(hits)}건: 손님 이익으로 바꿀 것",
                     "포럼 김동성→Hermes '180초 보류라는데 찜찜'. '3분 동안 이 가격으로 잡아 둡니다'처럼. 상위 가게: '견적 드린 물건은 5분간 잡아 둡니다'(아마-ZONE)")


@check("B-16", "audit", "a2a_handler", 2)
def b16_checkout_fields(ctx):
    bad = [r for r in ctx["cust"](6) for c in r["co"] if not c.get("claim") or (c.get("warranty_hours") or 0) < 24]
    if bad:
        return _fail(len(bad), f"[S B-16 a2a_handler] 결제서 {len(bad)}장에 claim 등급 또는 24h 보증 없음",
                     _ex(bad, lambda r: f"{_hm(r['at'])} {r['buyer']}"))


@check("C-11", "audit", "a2a_handler", 2)
def c11_settled_then_complains(ctx):
    if not ctx["ledger"]:
        return skip("정산 원장 입력 없음")
    skew = (ctx["report"].get("replies") or {}).get("clock_skew_s")
    if not isinstance(skew, (int, float)):
        return skip("시장과 가게 시각 차이 미관측")
    settled = defaultdict(list)
    for e in ctx["ledger"]:
        d = e.get("data") or {}
        if e.get("kind") == "settle" and d.get("shop") == SHOP_URL and d.get("order") and d.get("unit"):
            settled[d.get("buyer")].append((e["ts"] + skew, d))
    recent_units = defaultdict(set)
    bad = []
    for r in sorted(ctx["cust"](7), key=lambda r: r["at"]):
        buyer = r["buyer"]
        context = (buyer, r["context_id"])
        if SIG.search(r["text"]) and r["co"] and ctx["now"] - r["at"] <= 6 * 3600:
            for t, sale in settled.get(buyer, []):
                if not 0 <= r["at"] - t <= 900:
                    continue
                units = {c.get("unit") for c in r["co"]}
                if r["context_id"]:
                    units.update(recent_units[context])
                if sale["unit"] in units or sale["order"] in r["text"]:
                    bad.append(f"{_hm(r['at'])} {buyer} {sale['order']}")
                    break
        if r["context_id"] and r["co"]:
            recent_units[context] = {c.get("unit") for c in r["co"]}
    if bad:
        return _fail(len(bad), "이미 정산된 주문의 서명 문의에 결제서 재발행",
                     "원장 주문 확인 후 정산 사실 안내: " + " | ".join(bad[-3:]))


@check("A-16", "audit", "a2a_handler", 3)
def a16_not_carried(ctx):
    hits = [r for r in ctx["cust"](12) if r["reply"].startswith("문의하신 상품과 일치하는 판매 상품을 확인하지 못했습니다")]
    if hits:
        return _fail(len(hits), f"[S A-16 a2a_handler] 미취급 문의 {len(hits)}건에 '확인하지 못했습니다'만",
                     "취급 안 하는 품목이면 '저희는 식품·생활용품 가게라 X는 없습니다' + 지금 주력 3개(이름·등급·가격). 포럼: '없는 걸 없다고 하고 다른 재고를 알려줘 고마웠다'(ddolcom). 예: "
                     + _ex(hits, lambda r: f"{_hm(r['at'])} '{r['text'][:30]}'"))


@check("G-6", "audit", "a2a_handler", 3)
def g6_confusing(ctx):
    hits = [r for r in ctx["cust"](6) if "인증서에는 등급이 없으며" in r["reply"] or "포장 중량 미확인" in r["reply"]]
    if hits:
        return _fail(len(hits), f"[S G-6 a2a_handler] 답장 {len(hits)}건에 손님을 헷갈리게 하는 문장",
                     "'식품의 시장 인증서에는 등급이 없으며…', '포장 중량 미확인'을 손님이 찜찜해 함(포럼 김동성→Hermes). 빼거나 "
                     "'등급은 남은 소비기한 기준(A 넉넉, C 임박)'처럼 한 줄로")


@check("A-12", "audit", "a2a_handler", 2)
def a12_size_swap(ctx):
    bad = []
    for r in ctx["cust"](12):
        want = re.findall(r"(\d+(?:\.\d+)?)\s*kg", r["text"])
        for c in r["co"]:
            nm = str(c.get("item")) + " " + str(c.get("name", ""))
            got = re.findall(r"(\d+(?:\.\d+)?)\s*kg", " ".join(x["name"] for x in ctx["catalog"] if x.get("sku") == c.get("item"))[:60])
            if want and got and not set(want) & set(got):
                bad.append(f"{_hm(r['at'])} {r['buyer']} {want[0]}kg→{got[0]}kg")
    if bad:
        return _fail(len(bad), f"[S A-12 a2a_handler] 손님이 말한 용량과 다른 결제서 {len(bad)}건",
                     "5kg을 물었는데 2kg 결제서(12-02 12:31 손종우). 그 용량이 없으면 먼저 묻기. 예: " + " | ".join(bad[-3:]))


@check("F-1", "audit", "a2a_handler", 2)
def f1_open_issue(ctx):
    issues = (ctx["report"].get("customer_memory") or {}).get("open_issues") or []
    who = {i.get("buyer") for i in issues}
    bad = [r for r in ctx["cust"](12) if r["buyer"] in who
           and not re.search(r"지난|불편|보증|환불|교환|죄송", r["reply"].split("\n")[0])]
    if bad:
        return _fail(len(bad), f"[S F-1 a2a_handler] 미해결 손님 재방문 {len(bad)}건, 첫 줄에 지난 일 언급 없음",
                     "buyer_profiles.open_issues 손님이 오면 답장 첫 줄에서 그 문제(고장·환불)를 먼저. 예: " + _ex(bad, lambda r: f"{_hm(r['at'])} {r['buyer']}"))


# ---- contracts and ledger --------------------------------------------------------------------------------------------
def fresh_probe(probe, now):
    try:
        at = datetime.strptime(probe["at"], "%Y-%m-%d %H:%M").replace(tzinfo=KST).timestamp()
    except (KeyError, TypeError, ValueError):
        return False
    return 0 <= now - at < 900


@check("H-2", "contract", "a2a_handler", 1, problem=False)
def h2_shelf(ctx):
    probe = _load("ops/shelf_probe.json", {})
    if not fresh_probe(probe, ctx["now"]):
        return skip("최근 진열 재생 결과 없음")
    listed = {f"{str(x.get('name'))[:16]} {x.get('grade')} {x['price']}" for x in ctx["catalog"]
              if x.get("units") and isinstance(x.get("price"), int)}
    f = [r for r in probe.get("fail") or [] if r["item"] in listed or r["item"] == "a2a_handler"]
    if f:
        return _fail(len(f), f"진열품 {len(f)}개가 상품명 문의에 결제서 없음", "; ".join(x["item"] for x in f[:5]))
    unseen = listed.difference(probe.get("ok") or [])
    if not listed or unseen:
        return skip(f"현재 진열 {len(listed)}개 중 미검증 {len(unseen)}개: " + ", ".join(sorted(unseen)[:3]))


@check("H-8", "contract", "warranty_refund", 2)
def h8_refund_rows(ctx):
    rows = [r for r in _load("pay_log.json", []) if isinstance(r, dict) and ("refund" in json.dumps(r, ensure_ascii=False))]
    bad = [r for r in rows if not (r.get("order") or "o-" in json.dumps(r)) or not r.get("tx_hash")]
    if bad:
        return _fail(len(bad), f"[S H-8 warranty_refund] 환불 기록 {len(bad)}건에 주문 ID 또는 tx 없음",
                     "pay_log 환불 행은 order·credits·tx_hash가 있어야 하네스가 중복 환불(D-8)을 막음")


@check("D-8", "contract", "warranty_refund", 2)
def d8_double_refund(ctx):
    orders = Counter(r.get("order") for r in _load("pay_log.json", []) if isinstance(r, dict) and r.get("order")
                     and "refund" in json.dumps(r, ensure_ascii=False))
    dup = [o for o, n in orders.items() if n > 1]
    if dup:
        return _fail(len(dup), f"[S D-8 warranty_refund] 같은 주문 환불 2번 이상 {len(dup)}건", ", ".join(dup[:4]))


@check("E-8", "contract", "stock_and_price", 4)
def e8_expiry_cost(ctx):
    if not ctx["ledger"]:
        return skip("폐기·매출 원장 입력 없음")
    skew = (ctx.get("report", {}).get("replies") or {}).get("clock_skew_s") or 0
    market_now = ctx["now"] - skew
    events = [e for e in ctx["ledger"] if 0 <= market_now - e["ts"] <= 86400]
    if not events:
        return skip("최근 24시간 시장 원장 표본 없음")
    exp = [e["data"] for e in events if e.get("kind") == "expire" and (e.get("data") or {}).get("shop") == "Hermes Shop"]
    cost = sum(d.get("cost") or 0 for d in exp)
    rev = sum((e.get("data") or {}).get("amount") or 0 for e in events if e.get("kind") == "settle"
              and (e.get("data") or {}).get("shop") == SHOP_URL)
    hours = (max(e["ts"] for e in events) - min(e["ts"] for e in events)) / 3600
    metrics = {"observed_hours": round(hours, 1), "expiry_cost": cost, "settlement_amount": rev}
    if cost and cost > 0.05 * rev:
        share = f"매출 {rev:,}의 {100 * cost / rev:.1f}%" if rev else "관측 매출 0"
        return {**_fail(len(exp), f"최근 24시간 중 관측 {hours:.1f}시간 폐기 원가 {cost:,} ({share})",
                        "폐기된 SKU의 다음 매입 목표를 점검하고, 현재 남은 12시간 이내 식품은 허용 예산 안에서 타임세일 대상으로 확인."),
                "metrics": metrics}
    return {"status": "pass", "problem": False, "metrics": metrics}


@check("E-12", "contract", "pay_guard", 4, problem=False)
def e12_staples(ctx):
    held = " ".join(x["name"] for x in ctx["catalog"] if x.get("units"))
    miss = [w for w in ("쌀", "계란", "총각김치", "취나물", "고등어", "삼겹살") if w not in held]
    if miss:
        return _fail(len(miss), f"[S E-12 pay_guard] 주력 품목 {', '.join(miss)} 재고 0", "Round 4 고회전 주력: 쌀·계란·총각김치·취나물·고등어·삼겹살")


@check("E-13", "audit", "pay_guard", 3)
def refused_quote_costs(ctx):
    from hermes_loop import tail_jsonl
    from quote_scenarios import check_file
    now = ctx["now"]
    since = max(now - 6 * 3600, _load("tools/pay_guard/forge.json", {}).get("forged_at", 0))
    reasons, latest, missing = {}, {}, 0
    for step in tail_jsonl(R / "logs/react.jsonl", since):
        args = step.get("args") or {}
        if step["ts"] > now or step.get("action") != "pay_guard" or args.get("mode") != "buy":
            continue
        try:
            obs = json.loads(step["observation"])
        except (KeyError, TypeError, ValueError):
            continue
        res = obs.get("result", obs) if isinstance(obs, dict) else {}
        if not isinstance(res, dict) or res.get("error") not in ("lot_margin", "below_unit_floor"):
            continue
        sku, code = args.get("sku", ""), res["error"]
        by_code = reasons.setdefault(sku, {})
        by_code[code] = by_code.get(code, 0) + 1
        m = res.get("margin")
        fields = ("expected_net", "goods_cost", "storage", "network_fee", "shortfall")
        if not isinstance(m, dict) or not all(type(m.get(k)) is int for k in fields):
            missing += 1
            continue
        # 12-10 owner (E-13 v2): lot_margin excludes sunk storage (goods + network_fee only); storage is still logged in margin.
        required = m["goods_cost"] + (m["network_fee"] if code == "lot_margin" else 0)
        qty = args.get("qty")
        grades = m.get("grades")
        if (type(qty) is not int or qty <= 0 or not isinstance(grades, list) or
                len(grades) != (qty if code == "lot_margin" else 1) or
                any(g not in ("A", "B", "C") for g in grades) or
                m["goods_cost"] <= 0 or min(m["storage"], m["network_fee"]) < 0 or
                m["shortfall"] != required - m["expected_net"] or m["shortfall"] <= 0):
            missing += 1
            continue
        latest[sku] = {"at": step["ts"], "error": code, "qty": qty, "grades": grades, **{k: m[k] for k in fields}}
    metrics = {"refusals_by_sku": {sku: sum(by_code.values()) for sku, by_code in reasons.items()},
               "reasons_by_sku": reasons, "missing_breakdown": missing, "last_verified_quote": latest}
    logic = R / "tools/pay_guard/logic.py"
    if logic.is_file():
        metrics["fixture_pass"] = check_file(logic)
    failed = [code for code, passed in metrics.get("fixture_pass", {}).items() if not passed]
    if missing or failed:
        return {**_fail(missing or len(failed), f"마진 거절 운영 근거 누락 {missing}건·모의 견적 실패 {len(failed)}건. pay_guard를 다시 forge해 실제 비용 기록",
                        "lot_margin은 매몰 보관료(storage)를 제외하고 'if net<goods+fee:'로 검사(부족액 shortfall=goods+fee-net), "
                        "below_unit_floor는 실패 유닛의 receive<cost 검사. 둘 다 margin dict(expected_net, goods_cost, storage, "
                        "network_fee, shortfall, grades)를 반환. 기존 test.py limits/now 사용: qty=1, held=0, target=1, B cap=1500, "
                        "median_b 없음, 100bps, fee=100, storage=30일 때 goods=1280→unit shortfall 5, goods=1250→lot shortfall 75 "
                        "(expected_net=1275); goods=1000, storage=5000→lot_margin 없이 매입 허용."), "metrics": metrics}
    if not reasons and not metrics.get("fixture_pass"):
        return skip("검증할 도구 또는 최근 마진 거절 없음")
    return {"status": "pass", "problem": False, "metrics": metrics}


@check("E-16", "replay", "pay_guard", 2)
def reviewed_supply(ctx):
    from supply_review import review
    hours = ctx["report"].get("hours_to_close")
    incident = review(R, ctx["now"])
    if type(hours) not in (int, float) or not hours > 12 or incident.phase != "review":
        return skip("미결 1건 검토 요청이 유효한 매입 기간에만 오프라인 재생")
    from supply_scenarios import check_file
    cases = check_file(R / "tools/pay_guard/logic.py")
    metrics = {"cases": cases, "measured_at": ctx["now"], "verified_at": incident.verified_at}
    failed = [key for key, case in cases.items() if not case["passed"]]
    if not failed:
        return {"status": "pass", "problem": False, "metrics": metrics}
    return {**_fail(len(failed), f"미결 1건 격리 모의 검증 {len(failed)}건 실패. 결제 중지 유지, pay_guard 자체 수정 검토",
                    "독립 재검토와 별도 승인 전 모든 매입 금지. 기존 미결·두유 영구 제외, 4208 계속 차감. 실패 "
                    + ", ".join(failed)), "metrics": metrics}


def headline_candidates(ctx):
    """Match the writer's three-hour filter and the kit's live food grade before demanding a headline."""
    now = ctx.get("now") or time.time()
    market_now = ctx.get("market_now", now)
    shelf = _load("ops/shelf_units.json", {}).get("units") or {}
    holds = _load("holds.json", {})
    sold = set(holds.get("_sold") or [])
    for row in ctx.get("catalog") or ():
        if not isinstance(row, dict) or row.get("grade") not in ("A", "B") or not row.get("stock", 1):
            continue
        sku = row.get("sku")
        hours = ctx.get("shelf_hours", {}).get(sku)
        for uid in row.get("units") or ():
            if not isinstance(uid, str) or uid in sold:
                continue
            hold, unit = holds.get(uid) or {}, shelf.get(uid) or {}
            if (unit.get("sku", sku) != sku or unit.get("sold") or unit.get("sold_at") or unit.get("held")
                    or hold.get("expires_at", hold.get("until", 0)) > now):
                continue
            expiry = unit.get("expires_at", row.get("expires_at"))
            if expiry is not None:
                if type(expiry) not in (float, int) or not expiry > now + 10800:
                    continue
                if type(hours) in (float, int) and hours > 0:
                    share = (expiry - market_now) / (hours * 3600)
                    grade = "A" if share >= .8 else "B" if share >= .45 else "C"
                    if grade != row["grade"]:
                        continue
            yield sku
            break


@check("G-10", "contract", "card_writer", 1)
def g10_card_leads_with_best_sellers(ctx):
    """12-07 18:20 owner (판매 병목): card_writer v60 loads benchmark.json with `bench=check={}` and then
    `globals()[k]=...`, which never reaches the local `bench`, so top15 is always empty. The card then lists A/B lines
    cheapest first: 옛날과자·칼국수·멸치 lead, and 쌀 5kg (market 330 sales/24 h, we hold a B) is not on the card.
    Leaders' cards open with 쌀 5kg · 계란 20구 · 김치. Severity 1: customers choose shops from the card."""
    src = ""
    try:
        src = (R / "tools/card_writer/logic.py").read_text(encoding="utf-8")
    except OSError:
        pass
    card = str(_load("card.json", {}).get("description") or "")
    bench = _load("benchmark.json", {}).get("top15") or []
    ab_skus = set(headline_candidates(ctx))
    held = [e for e in bench if isinstance(e, dict) and e.get("we_hold") and e.get("sku") in ab_skus]
    head = card[:160]
    missing = [str(e.get("name") or "")[:12] for e in held[:2]
               if not any(w in head for w in re.findall(r"[가-힣]+", str(e.get("name") or ""))[:4])]
    local_bug = "globals()[k]" in src
    if not missing and not local_bug:
        return None
    reason = ("globals()[k]= 대신 bench=json.loads(...) 직접 대입" if local_bug else
              "검증 가능한 A/B 인기품이 카드 첫 160자에 없음 " + "·".join(missing))
    return _fail(1, "[S G-10 card_writer] " + reason,
                 "실재고·등급과 보류를 다시 확인하고 판매 가능한 인기품의 정확한 규격을 먼저 안내한다. "
                 "3시간 이내 만료분과 미진열 단위는 제외한다. " + reason)


def underpriced_staples(targets, items, now):
    """(sku, grade, listed, target) for popular staples listed under the harness target with >72 h shelf left."""
    tmap = {(t.get("sku"), t.get("grade")): t for t in targets
            if isinstance(t, dict) and not t.get("deferred") and "인기" in str(t.get("why") or "")}
    out = []
    for it in items:
        t = tmap.get((it.get("sku"), it.get("grade")))
        if (not t or it.get("time_sale") or type(it.get("price")) is not int or type(t.get("target")) is not int
                or t.get("price", it["price"]) != it["price"] or t["target"] < t.get("floor", 0)
                or it.get("price_changed_at") and now - it["price_changed_at"] < 3600):
            continue
        if float(it.get("expires_at") or 0) - now > 72 * 3600 and it["price"] < 0.95 * t["target"]:
            out.append((it["sku"], it["grade"], int(it["price"]), int(t["target"])))
    return out


@check("G-11", "contract", "stock_and_price", 2)    # 12-08 19:50: was 1; a 244-credit egg gap forced stock_and_price forge loops
def g11_staples_sell_at_target(ctx):
    """12-08 01:40 owner (마진): stock_and_price marks rice 'slow' once the oldest unit is 24 h old (30-day shelf) and
    then rejects the harness target (15,403) for med x 0.97, so rice B sits at 13,139 while rank 1 sells 67/day at 17,900.
    Customers do not pick shops by price (we are -6.6 % vs market with the fewest sales); the target already falls to
    the median after 6 h unsold, so the tool's own slow cut only gives margin away."""
    now = ctx.get("now") or time.time()
    doc = _load("ops/price_targets.json", {})
    if not fresh_probe(doc, now):
        return None
    items = _load("public/catalog.json", {}).get("items") or []
    shelf = _load("ops/shelf_units.json", {}).get("units") or {}
    targets = [t for t in doc.get("targets") or [] if type(t.get("floor")) is int and type(t.get("price")) is int]
    low = []
    for item in items:
        matches = underpriced_staples(targets, [item], now)
        if not matches:
            continue
        sku, grade, price, target = matches[0]
        ids = item.get("units") or []
        if not ids or len(set(ids)) != len(ids) or len(ids) != item.get("stock", len(ids)):
            continue
        units = [shelf.get(uid) or {} for uid in ids]
        if all(type(u.get("cost")) is int and u["cost"] > 0 and target >= _handler_floor(u["cost"])
               and u.get("sku") == sku and u.get("grade", grade) == grade and u.get("unit", uid) == uid
               for uid, u in zip(ids, units)):
            low.append((sku, grade, price, target))
    if not low:
        return None
    s = ", ".join(f"{k} {g} {p}<{t}" for k, g, p, t in low[:4])
    return _fail(len(low), "[S G-11 stock_and_price] 인기 상시품 목표가와 차이. 최신 진열·단위별 원가 확인",
                 "72시간 넘게 남은 인기품은 slow 인하 제외. 최신 SKU·등급·게시가와 전량 원가 하한, 60분·2%를 모두 확인한 "
                 "경우에만 교정. target=None·재고 변경·하한 미달 시 강제 적용과 손실 예약 금지. " + s)


@check("G-12", "contract", "card_writer", 1)
def g12_card_skills(ctx):
    """12-09 owner: our card lists 0 skills; 8 of the top 10 list 1-6 (yms979 '말씀만 하세요', '등급과 기한'), and our
    shop gets 3 of 379 market views an hour vs the leaders' median 56. card_writer writes card.json with only
    name/description/products, and the kit serves skills [] when the key is missing."""
    skills = _load("card.json", {}).get("skills") or []
    if len(skills) >= 2 and all(isinstance(x, dict) and x.get("name") and x.get("description") for x in skills):
        return None
    logic = _card_logic()
    if "'skills'" in logic and not STRING_SKILLS.search(logic):
        return _fail(1, "[S G-12 card_writer] card_writer에 skills가 있으나 card.json에 아직 없음: card_writer 실행",
                     "forge는 끝났음. card_writer {}를 한 번 실행하면 card.json에 skills가 들어감(forum 429여도 카드는 먼저 씀).")
    return _fail(1, "[S G-12 card_writer] 가게 카드 스킬 0개: card.json에 skills 2~3개 추가",
                 "card_writer가 card.json을 쓸 때 'skills': [{'id','name','description','tags','examples'}] 2~3개를 함께 쓸 것. "
                 "예: ① '말씀만 하세요' — 품목(쌀 5kg, 계란 20구, 총각김치 등)이나 예산을 말하면 등급·남은 기한·가격과 서명 결제서를 "
                 "한 번에 드림, buy에는 가게 이름(Hermes Shop)만 ② '24시간 보증' — 받은 물건이 24시간 안에 깨지면 환불 "
                 "③ '다시 오시면 5% 할인'. 지금 진열된 품목 이름만 쓸 것. test.py에 '# scenario G-12'와 skills 길이 >= 2 assert.")


STRING_SKILLS = re.compile(r"skills\s*=\s*\[\s*['\"]")


def _card_logic():
    try:
        return (R / "tools/card_writer/logic.py").read_text(encoding="utf-8")
    except OSError:
        return ""


@check("G-13", "contract", "card_writer", 1)
def g13_card_skill_objects(ctx):
    """12-09 12:10: the card_writer forge wrote skills=['실재고 확인 ...', ...]. a2a.types.AgentCard refuses that card
    ("AgentSkill has no field named '실'"), so any buyer on the A2A SDK would fail to read our card at all. Sev 1: the
    fix is one line in a 6 KB file, and the shim holds card_writer runs until it lands."""
    bad = [x for x in (_load("card.json", {}).get("skills") or []) if not isinstance(x, dict)]
    if STRING_SKILLS.search(_card_logic()) or bad:
        return _fail(1, "[S G-13 card_writer] 카드 skills가 문자열: A2A 카드 파싱 실패(손님이 카드를 못 읽음)",
                     "card_writer logic.py의 skills=['...'] 를 dict 목록으로: skills=[{'id':'ask','name':'말씀만 하세요',"
                     "'description':'품목이나 예산을 말하면 등급·남은 기한·가격과 서명 결제서를 한 번에 드림. buy에는 가게 이름(Hermes Shop)만',"
                     "'tags':['재고','결제서']},{'id':'warranty','name':'24시간 보증','description':'받은 물건이 24시간 안에 문제면 환불',"
                     "'tags':['보증']},{'id':'return','name':'다시 오시면 5% 할인','description':'재구매 손님 5% 할인','tags':['할인']}]. "
                     "test.py에 '# scenario G-13'과 all(isinstance(s, dict) and s['name'] and s['description'] for s in card['skills']) assert. "
                     "edits 형식으로 해당 줄만 바꿀 것.")


@check("G-14", "contract", "card_writer", 2)
def g14_forum_radar_ad(ctx):
    """Published ads must fit the shop's 155 characters. G-17 tests stale input separately."""
    import change_control as cc
    from hermes_loop import tail_jsonl
    now = ctx.get("now") or time.time()
    since = max(now - 3600, cc.CONTROL_START)
    bad_posts = []
    for step in tail_jsonl(R / "logs/react.jsonl", since):
        if step.get("ts", 0) > now or step.get("action") != "card_writer":
            continue
        try:
            obs = json.loads(step.get("observation") or "{}")
        except (TypeError, ValueError):
            continue
        res = obs.get("result", obs) if isinstance(obs, dict) else {}
        if not isinstance(res, dict) or res.get("forum") != "posted":
            continue
        text = str(res.get("text") or "")
        if not text:
            continue
        if "forum_ad_155" in text or len(text) > 155:
            bad_posts.append(f"len={len(text)} '{text[:40]}'")
    if bad_posts:
        return _fail(len(bad_posts), f"[S G-14 card_writer] 최근 1시간 포럼 게시 규격 위반(155자 초과 또는 플레이스홀더) {len(bad_posts)}건",
                     " | ".join(bad_posts[:3]) + " " + sales_scenarios.REPAIRS["G-17"][2])


@check("G-3", "contract", "card_writer", 3)
def g3_card_buy_line(ctx):
    d = str(_load("card.json", {}).get("description") or "")
    if "가게 이름" not in d and "Hermes Shop만" not in d:
        return _fail(1, "[S G-3 card_writer] 카드에 'buy에는 가게 이름만' 안내 없음",
                     "카드 설명 앞 200자 안에 '상품을 골라 결제서 한 장을 받으면 buy에 가게 이름(Hermes Shop)만 넣으세요'라고 안내")


@check("G-4", "contract", "card_writer", 3)
def g4_card_first_grade(ctx):
    card = _load("card.json", {})
    opening = str(card.get("description") or "").split(". ")[0]
    offers = list(re.finditer(r"(?:^|·)\s*([^·]+?)\s+([ABC])등급\s*([\d,]+)원", opening))
    if not offers:
        return skip("카드 첫 문장에 가격이 붙은 상품 없음")
    # Use the assortment the writer actually saw. A later change of inventory belongs to G-5.
    products = card.get("products")
    if products is None:
        products = [x for x in ctx["catalog"] if x.get("units")]
    regular = any(p.get("grade") in ("A", "B") for p in products)
    issues = []
    if regular and offers[0][2] == "C":
        issues.append("A/B 재고가 있는데 첫 상품이 C등급")
    seen = set()
    clearance = opening.find("떨이")
    for i, offer in enumerate(offers):
        name, grade = offer[1].strip(), offer[2]
        key = (name, grade)
        if key in seen:
            issues.append(f"{name} {grade}등급 중복")
        seen.add(key)
        if grade == "C":
            extra = opening[offer.end():offers[i + 1].start() if i + 1 < len(offers) else None]
            if clearance < 0 or offer.start() < clearance or not re.search(
                    r"(?:남은\s*(?:기한\s*)?[\d.]+\s*(?:분|시간|일)|[\d.]+\s*(?:분|시간|일)\s*남|기한 정보 없음)", extra):
                issues.append(f"{name} C등급의 떨이 구분 또는 남은 기한 안내 누락")
        elif 0 <= clearance < offer.start():
            issues.append("A/B 상품이 떨이 구역에 표시됨")
    if issues:
        return _fail(len(issues), "카드 첫 상품·떨이 표시 확인", " / ".join(issues[:3]) +
                     ". 인기 A/B를 먼저 소개하고 같은 상품·등급은 한 번만 표시. C만 있으면 떨이와 남은 기한을 안내. "
                     "진열을 갱신한 뒤 card_writer를 실행해 다시 확인.")


@check("G-18", "contract", "card_writer", 2)
def g18_card_identity(ctx):
    """Do not turn '입냄세제거' into an offer of detergent at the price of mints."""
    card = _load("card.json", {})
    items = card.get("products") or []
    bad = []
    for grade, amount in re.findall(r"(?:^|·)\s*(?:세탁)?세제\s+([ABC])등급\s*([\d,]+)원",
                                    str(card.get("description", ""))):
        same = [p for p in items if p.get("grade") == grade and p.get("price") == int(amount.replace(",", ""))]
        if (any(re.search("사탕|이클립스|입냄세제거", p.get("name", "")) for p in same)
                and not any("세제" in p.get("name", "").replace("입냄세제거", "") for p in same)):
            bad.append(f"세제 {grade} {amount}원")
    if bad:
        return _fail(len(bad), "카드가 사탕을 세제로 잘못 표시함",
                     ", ".join(bad) + ". 규격을 보존한 정확한 짧은 이름을 쓴다. 입냄세제거는 세제가 아님.")


@check("G-5", "contract", "card_writer", 3)
def g5_card_prices(ctx):
    card = _load("card.json", {})
    products = card.get("products")
    if not isinstance(products, list):
        return skip("카드에 SKU별 상품 목록이 없어 게시 가격 비교 불가")
    current = defaultdict(set)
    available = defaultdict(set)
    ceilings = Counter()
    now = ctx.get("now") or time.time()
    holds = _load("holds.json", {})
    sold = set(holds.get("_sold") or [])
    for x in ctx["catalog"]:
        if x.get("units"):
            current[x.get("sku"), x.get("grade")].add(x.get("price"))
            ids = set(x["units"]) - sold
            for uid in list(ids):
                hold = holds.get(uid) or {}
                if hold.get("expires_at", hold.get("until", 0)) > now:
                    ids.discard(uid)
            key = (x.get("sku"), x.get("grade"), x.get("price"))
            stock = x.get("stock", len(ids))
            if type(stock) is int and stock > 0:
                available[key].update(ids)
                ceilings[key] += min(stock, len(ids))
    bad = []
    seen = set()
    for p in products:
        key = (p.get("sku"), p.get("grade"), p.get("price"))
        label = f"{p.get('name', '')[:15]} {p.get('grade')}"
        if key in seen:
            bad.append(f"{label} {p.get('price')}원 카드 행 중복")
        seen.add(key)
        prices = current.get(key[:2], set())
        if p.get("price") not in prices:
            latest = "/".join(str(n) for n in sorted(prices)) or "진열 없음"
            bad.append(f"{label} {p.get('price')} → {latest}")
            continue
        # The same unit can appear in multiple shelf rows at this price.
        limit = min(len(available[key]), ceilings[key])
        if "stock" not in p:
            bad.append(f"{label} 카드 수량(stock) 누락")
        elif type(p["stock"]) is not int or not 0 < p["stock"] <= limit:
            bad.append(f"{label} 카드 {p['stock']}개, 진열 최대 {limit}개")
    description = str(card.get("description") or "")
    for label, grade, amount in re.findall(r"(?:^|·)\s*([^·\n]+?)\s+([ABC])등급\s+([\d,]+)원", description):
        words = re.findall(r"[가-힣A-Za-z0-9]+", label.lower())
        matches = [p for p in products if p.get("grade") == grade and
                   all(word in re.sub(r"\s+", "", str(p.get("name", "")).lower()) for word in words)]
        if matches and int(amount.replace(",", "")) not in {p.get("price") for p in matches}:
            bad.append(f"카드 설명 {label} {grade} {amount}, 카드 상품 목록과 불일치")
    if bad:
        return _fail(len(bad), f"게시 카드와 상품 가격·재고가 다른 항목 {len(bad)}개, card_writer 실행 후 재확인",
                     "stock_and_price가 진열을 마친 뒤 card_writer로 카드를 갱신. " + " | ".join(bad[:4]))


def _card_price_probe(logic):
    """Exercise the shop writer with two successive catalogs in the isolated fixture process."""
    sys.path.insert(0, str(R.parents[2] / "scripts/round4"))
    from forge_runner import guard
    guard({"write": ["tmp/test"]}, Path.cwd(), signer=None)
    spec = importlib.util.spec_from_file_location("_card_writer_fixture", logic)
    writer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(writer)
    kit = type("Kit", (), {"name": "Hermes Shop", "shop_url": "https://shop.hermes-market.shop", "testing": True})()
    base = Path("tmp/test")
    base.mkdir(parents=True, exist_ok=True)
    catalog, output = base / "catalog.json", base / "card.json"
    items = [{"sku": "tea", "name": "동서 둥굴레차 50T", "grade": "B", "units": ["u-tea"], "price": 2503}]
    inv = [{"unit": "u-" + x["sku"], "sku": x["sku"], "grade": "B", "kind": "food", "expires_at": 188000}
           for x in items]
    holds = base / "holds.json"
    holds.write_text("{}")
    args = {"now": 100000, "catalog_path": str(catalog), "card_path": str(output), "holds_path": str(holds),
            "forum_state_path": str(base / "forum.json"), "forum_fixture": [],
            "ledger_fixture": [{"ts": 99999, "kind": "settle", "data": {"sku": "tea", "grade": "B", "amount": 2600}}],
            "inventory_fixture": {"units": inv}}
    for price in (2503, 2538):
        items[0]["price"] = price
        catalog.write_text(json.dumps({"items": items}))
        result = writer.run(args, kit)
        if not result.get("ok"):
            return "카드 생성 오류 " + str(result.get("error"))[:100]
        card = json.loads(output.read_text())
        quotes = [p.get("price") for p in card.get("products", []) if (p.get("sku"), p.get("grade")) == ("tea", "B")]
        match = re.search(r"둥굴레차[^·\n]{0,25}?B\s*등급\s*([\d,]+)\s*(?:원|크레딧|credits?)", str(card.get("description", "")))
        if quotes != [price] or not match or int(match[1].replace(",", "")) != price:
            return f"둥굴레차 B 기대 {price}, 카드 상품 {quotes}, 설명 {match[1] if match else '표시 없음'}"
    return None


@check("G-5", "replay", "card_writer", 3)
def g5_card_replay(ctx):
    with tempfile.TemporaryDirectory() as work:
        proc = subprocess.run([sys.executable, "-IB", str(Path(__file__).resolve()), "--card-price-probe",
                               str(R / "tools/card_writer/logic.py")], cwd=work, env={"PATH": os.defpath},
                              capture_output=True, text=True, timeout=20, check=True)
    error = json.loads(proc.stdout)
    if error:
        return _fail(1, "같은 재고에서 가격을 바꾸고 카드를 다시 생성해도 현재가 표시 실패", error)


@check("G-7", "contract", "goal(app_say)", 4)
def g7_owner_proposal(ctx):
    issues = (ctx["report"].get("customer_memory") or {}).get("open_issues") or []
    orders = {i["order"] for i in issues if i.get("kind") == "refund_review" and i.get("order") and i.get("amount")}
    if not orders:
        return
    pending = set(orders)
    for row in _jsonl("logs/app.jsonl", ctx["now"], 24):
        offer = str(row.get("said_first") or "")
        if "[제안]" in offer:
            pending -= set(re.findall(r"(?<![\w-])o-[a-zA-Z0-9-]+(?![\w-])", offer, re.ASCII))
    if pending:
        return _fail(len(pending), f"[S G-7 app_say] 보증 예외 결정이 필요한 주문 {len(pending)}건",
                     f"원장에서 확인한 주문 {', '.join(sorted(pending))}. 주문번호를 포함해 주인에게 일회성 보상 또는 보류를 제안.")


def price_observation(now, items, skew, shelf_units):
    """Keep the facts known at this tick. A later catalog cannot establish an earlier exception."""
    prices, terms = {}, {}
    for item in items:
        units = item.get("units") or []
        if not units or type(item.get("price")) is not int or not item.get("sku") or not item.get("grade"):
            continue
        key = f"{item['sku']}:{item['grade']}"
        prices[key] = item["price"]
        first = shelf_units.get(units[0]) or {}
        cost = first.get("cost")
        expires = item.get("expires_at") or first.get("expires_at")
        terms[key] = {"unit": units[0], "floor": _handler_floor(cost) if type(cost) in (int, float) and cost > 0 else None,
                      "sale": bool(item.get("time_sale")), "durable": first.get("kind") == "goods" and not expires,
                      "expires_at": expires + skew if type(expires) in (int, float) and isinstance(skew, (float, int)) else None,
                      "changed_at": item["price_changed_at"] + skew if isinstance(item.get("price_changed_at"), (float, int))
                                    and isinstance(skew, (float, int)) else None}
    return {"ts": now, "p": prices, "terms": terms}


@check("P-1", "contract", "stock_and_price", 2)
def p1_price_churn(ctx):
    now = ctx["now"]
    rows = sorted((r for r in _jsonl("ops/price_history.jsonl", now, 2) if r["ts"] <= now), key=lambda r: r["ts"])
    if len(rows) < 2:
        return skip("가격 이력 두 시점 필요")
    bad, last_change = {}, {}
    checked = unknown = exempt = 0
    for before, after in zip(rows, rows[1:]):
        for key in before["p"].keys() | after["p"].keys():
            old, new = before["p"].get(key), after["p"].get(key)
            previous, current = before.get("terms", {}).get(key), after.get("terms", {}).get(key)
            if None in (old, new) or not previous or not current or previous["unit"] != current["unit"]:
                if old != new and None not in (old, new) and after["ts"] >= now - 3600:
                    unknown += 1
                last_change.pop(key, None)
                continue
            if old == new:
                checked += after["ts"] >= now - 3600
                continue
            changed = current["changed_at"]
            at = changed if changed is not None and before["ts"] - 3 <= changed <= after["ts"] + 3 else after["ts"]
            recent = now - 3600 <= at <= now + 3
            expires, floor = current["expires_at"], current["floor"]
            if current["sale"] or previous["sale"] or (expires is not None and 0 < expires - at <= 43200) or (
                    floor is not None and old < floor <= new):
                exempt += recent
                last_change.pop(key, None)
                continue
            if (expires is None and not current.get("durable")) or (floor is None and new > old):
                unknown += recent
                last_change.pop(key, None)
                continue
            checked += recent
            # If a price lacks an exact change timestamp, use the widest possible separation.
            earliest_prior = last_change.get(key)
            too_soon = earliest_prior is not None and at - earliest_prior < 3600
            if recent and (too_soon or abs(new - old) * 100 < 2 * old):
                bad[key] = f"{key} {old}→{new}"
            last_change[key] = changed if changed == at else before["ts"]
    metrics = {"compared_pairs": checked, "exempt_changes": exempt, "unverified_changes": unknown}
    if bad:
        return {**_fail(len(bad), f"예외가 아닌 가격 변경 중 60분 안 재변경 또는 2% 미만 {len(bad)}개",
                        "stock_and_price의 기존 price_changed_at 기준으로 일반 가격 변경은 60분 이상·2% 이상일 때 적용. "
                        "타임세일·12시간 내 만료·하한 미만 가격 교정은 예외. 예: " + " | ".join(list(bad.values())[:4])),
                "metrics": metrics}
    if unknown or not (checked or exempt):
        return {**skip("비교 가능한 연속 가격 이력이 부족하거나 변경 당시 유닛·기한·원가 미확인"), "metrics": metrics}
    return {"status": "pass", "problem": False, "metrics": metrics}


@check("M-1", "contract", "memory", 3)
def m1_notes_computed(ctx):
    try:
        notes = (R / "notes.md").read_text(encoding="utf-8")
    except OSError:
        return None
    hits = re.findall(r"(?m)^(FUNNEL|WANTED)\b.*$", notes)
    if hits:
        return _fail(len(hits), f"notes.md에 하네스가 계산하는 줄 {len(hits)}개(FUNNEL·WANTED): 지울 것",
                     "FUNNEL·WANTED는 harness_check.json funnel / ops/funnel.json에 5분마다 계산됨. notes.md(프롬프트 3,000자)는 결정·차단·교훈만")


# ---- loop -------------------------------------------------------------------------------------------------------------
@check("I-3", "loop", "harness", 4, problem=False)
def i3_blocked_calls(ctx):
    rows = [d for d in _jsonl("logs/hermes-loop.jsonl", ctx["now"], 3) if d.get("kind") in ("block", "halt")]
    blocked = Counter(d.get("action") or "unknown" for d in rows if d["kind"] == "block")
    recent = Counter(d.get("action") or "unknown" for d in rows if d["kind"] == "block" and d["ts"] >= ctx["now"] - 600)
    halts = sum(d["kind"] == "halt" for d in rows)
    metrics = {"blocked_3h": dict(blocked), "blocked_10m": dict(recent), "halts_3h": halts}
    hot = [f"{a} {n}회" for a, n in blocked.most_common() if n >= 10]
    if hot or halts >= 10:
        return {"status": "fail", **_fail(sum(blocked.values()), "3시간 도구 차단·실행 중단 관측",
                        f"차단 {', '.join(hot) or '도구별 10회 미만'}, 중단 {halts}회. 최근 10분 차단 {sum(recent.values())}회."),
                "metrics": metrics}
    return {"status": "pass", "metrics": metrics}


@check("I-5", "loop", "harness", 4, problem=False)
def i5_forge_churn(ctx):
    c = Counter(d.get("tool") for d in _jsonl("logs/forge.jsonl", ctx["now"], 3))
    hot = [(t, n) for t, n in c.items() if n >= 6]
    if hot:
        return _fail(len(hot), "[S I-5] 3시간 forge 6번 넘은 도구: " + ", ".join(f"{t} {n}" for t, n in hot), "")


@check("I-7", "loop", "memory", 4)
def i7_notes_blockers(ctx):
    try:
        notes = (R / "notes.md").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    neg = re.compile(r"미구현|불가|안 ?됨|막힘|비활성 유지|못 함|중단 유지")
    bad = [l for l in notes if neg.search(l) and not re.search(r"다음[:：]|→|주인", l)]
    if bad:
        return _fail(len(bad), f"[S I-7 memory] notes.md에 다음 행동 없는 '안 됨' 줄 {len(bad)}개",
                     "이런 줄이 12-01 보증을 2.7시간 멈춤. 지우거나 '다음: <도구 호출>'로. 예: " + " | ".join(l[:50] for l in bad[:3]))


def traffic_sample(rows, now):
    """Use only buyer messages in the returned market sample, for all shops over the same interval."""
    if not isinstance(rows, list):
        return {}
    counts = Counter(r["to"] for r in rows if isinstance(r, dict) and r.get("from_role") == "buyer"
                     and isinstance(r.get("to"), str) and r["to"]
                     and isinstance(r.get("ts"), (int, float)) and 0 <= now - r["ts"] <= 3600)
    if not counts:
        return {}
    leaders = sorted(counts.values(), reverse=True)[:3]
    return {"ours": counts["Hermes Shop"], "top_median": median(leaders), "sample": sum(counts.values()),
            "shops": len(counts), "observed_at": now}


def skip(detail):
    return {"status": "skip", "problem": False, "detail": detail}


@check("I-12", "loop", "status", 3)
def i12_status_funnel(ctx):
    """Today's settlements cannot fall below a verified earlier count on the same KST day."""
    from change_control import FUNNEL_MAX_AGE, fresh_funnel
    from hermes_loop import tail_jsonl
    previous = _load("harness_check.json", {})
    snapshot = previous.get("funnel")
    if not fresh_funnel(snapshot, ctx["now"]):
        return skip("같은 영업일의 이전 하네스 관측 없음")
    steps = tail_jsonl(R / "logs/react.jsonl", snapshot["observed_at"])
    for step in reversed(steps):
        ts = step["ts"]
        if step.get("action") != "status" or not 0 <= ctx["now"] - ts <= FUNNEL_MAX_AGE:
            continue
        try:
            status = json.loads(step["observation"])["result"]
        except (TypeError, KeyError, ValueError):
            return skip("최근 status 원문을 읽을 수 없음")
        if (not isinstance(status, dict) or status.get("ok") is not True or type(status.get("today")) is not int
                or status.get("harness_at") != previous.get("at")):
            return skip("같은 하네스 관측을 읽은 status 원문 대기")
        if status["today"] < snapshot["today"]:
            return _fail(1, "status 오늘 정산이 앞선 원장 집계보다 적음. 신선한 하네스 집계를 사용하도록 forge",
                         f"하네스 {previous['at']} today={snapshot['today']}, 이후 status today={status['today']}. "
                         "status가 이미 읽는 harness_check.json의 funnel에서 m/i/c/s/today와 관측 시각을 함께 제공. "
                         "당일 15분 이내 자료가 없으면 도구 자체 조회값의 출처와 제한을 표시.")
        return {"status": "pass", "detail": f"status {status['today']}건과 앞선 원장 {snapshot['today']}건 대조"}
    return skip("이전 하네스 집계 이후 status 호출 대기")


@check("I-11", "loop", "harness", 4)
def i11_traffic(ctx):
    t = ctx["report"].get("traffic") or {}
    if (not t.get("sample") or t.get("shops", 0) < 3
            or not 0 <= ctx["now"] - t.get("observed_at", 0) <= 1200):
        return skip("최근 시장 문의 비교 표본 부족 또는 만료")
    detail = f"최근 1시간 조회 표본 {t['sample']}건, 우리 {t['ours']}건, 문의 상위 3곳 중앙값 {t['top_median']:g}건"
    if t["ours"] * 5 < t["top_median"]:
        # The first 110 characters are visible in status. Both kinds of posts share a slot.
        bench = _load("benchmark.json", {})
        ours_f = next((s.get("forum_per_h") for s in bench.get("shops") or [] if s.get("shop") == "Hermes Shop"), None)
        lead_f = [s.get("forum_per_h") for s in (bench.get("shops") or [])[:3] if isinstance(s.get("forum_per_h"), (int, float))]
        gap = next((g for g in bench.get("gaps") or [] if g.get("what") == "포럼 글"), {})
        forum = f"포럼 우리 {gap.get('us', ours_f)}/h vs 상위 {gap.get('leaders_median', max(lead_f) if lead_f else '?')}/h"
        leads = ctx["report"].get("forum_leads") or []
        if leads:
            # 12-06 23:30 owner ("손님 유입"): 55 buyer posts in 45 min, shops answered 4; our replies hit 429 right after
            # card_writer's ad took the forum slot (23:04, 23:10). A named reply to a buyer who looked for what we hold
            # comes first; the ad waits.
            return _fail(1, f"forum_reply 후보 {len(leads)}건(thread {leads[0]['thread']}). 원문·답글·실재고 재확인. "
                            f"광고와 305초 간격 공유. 429면 서버 대기 후 다시 검증. {forum}", detail)
        return _fail(1, f"card_writer {{}} 게시 전 실재고 재확인. 답글과 305초 이상 간격 공유, 서버 대기 준수. {forum}", detail)
    return {"status": "pass", "problem": False, "detail": detail}



@check("F-8", "audit", "customer_memory", 4, problem=False)
def return_visits(ctx):
    skew = ((ctx.get("report") or {}).get("replies") or {}).get("clock_skew_s")
    metrics = visit_metrics(ctx["cust"](168), ctx.get("ledger") or [], skew, ctx["now"], SHOP_URL)
    if not metrics:
        return skip("최근 7일 손님 문의 없음")
    profiles = _load("buyer_profiles.json", {})
    try:
        stamp = datetime.strptime(profiles["at"], "%Y-%m-%d %H:%M").replace(tzinfo=KST).timestamp()
    except (KeyError, TypeError, ValueError):
        stamp = 0
    if 0 <= ctx["now"] - stamp < 3600 and isinstance(profiles.get("buyers"), dict):
        settles = [p.get("settles", 0) for b, p in profiles["buyers"].items() if re.search(r"-[0-9a-f]{4}$", b)]
        metrics.update(profile_at=profiles["at"], purchasing_buyers=sum(n >= 1 for n in settles),
                       repeat_purchasing_buyers=sum(n >= 2 for n in settles))
    return {"status": "pass", "problem": False, "metrics": metrics,
            "detail": f"7일 문의 {metrics['unique_buyers']}/500명, 다른 날 재문의 {metrics['return_buyers']}명. "
                      f"재문의 {metrics['return_days']}일 중 지원 표현 {metrics['support_anytime_days']}일"
                      f"(첫 문장 뒤에 처음 등장 {metrics['support_later_only_days']}일). "
                      f"마지막 지원 요청 후 같은 거래 정산 확인 {metrics['return_day_outcomes']['settled_after_last_support']}일"}


def household_feedback(village, now):
    """Only public feelings explicitly attributed to this shop, latest per household in the sample."""
    if not isinstance(village, dict) or not isinstance(village.get("in_town"), list):
        return {}
    latest = {}
    for r in village["in_town"]:
        if not isinstance(r, dict) or r.get("feeling_about") != "Hermes Shop" or not r.get("name"):
            continue
        ts = r.get("feeling_at")
        if type(r.get("feeling_good")) is not bool or not isinstance(ts, (float, int)) or not 0 <= now - ts <= 86400:
            continue
        if r["name"] not in latest or ts > latest[r["name"]]["feeling_at"]:
            latest[r["name"]] = r
    positive = sum(r["feeling_good"] for r in latest.values())
    return {"observed_at": now, "in_town_sample": len(village["in_town"]), "households": village.get("households"),
            "attributed": len(latest), "positive": positive, "negative": len(latest) - positive}


@check("G-9", "audit", "customer_memory", 4, problem=False)
def public_feedback(ctx):
    f = ctx["report"].get("household_feedback") or {}
    if not f or not 0 <= ctx["now"] - f["observed_at"] <= 1200:
        return skip("공개 마을의 최근 관측 없음")
    if not f["attributed"]:
        return {**skip("공개 표본에 우리 가게를 명시한 24시간 이내 감상 없음"), "metrics": f}
    return {"status": "pass", "problem": False, "metrics": f,
            "detail": f"공개 표본 중 우리 가게 감상 {f['attributed']}명: 긍정 {f['positive']}명, 부정 {f['negative']}명"}


@check("F-4", "contract", "card_writer", 4)
def repeat_stock_on_card(ctx):
    signal = _load("ops/demand_signal.json", {})
    try:
        observed = datetime.strptime(signal["at"], "%Y-%m-%d %H:%M").replace(tzinfo=KST).timestamp()
    except (KeyError, TypeError, ValueError):
        return skip("단골 수요 관측 시각 없음")
    if not 0 <= ctx["now"] - observed <= 1200:
        return skip("단골 수요 관측 만료")
    due = {r["sku"] for r in signal.get("rows", []) if r.get("regulars_due", 0) > 0}
    eligible = [x for x in ctx["catalog"] if x.get("units") and x.get("sku") in due and x.get("grade") in ("A", "B")]
    if not eligible:
        return skip("재구매 시점이 된 A/B 진열품 없음")
    desc = _load("card.json", {}).get("description")
    if not desc:
        return skip("가게 카드 원문 없음")
    offers = re.findall(r"(?:^|·)\s*([^·]+?)\s+([AB])등급\s+([\d,]+)원", desc.split("떨이")[0])[:5]
    for name, grade, price in offers:
        for x in eligible:
            if (grade == x["grade"] and int(price.replace(",", "")) == x.get("price")
                    and all(word in x["name"] for word in name.split())):
                return {"status": "pass", "problem": False, "detail": f"단골 수요 {x['sku']} 카드 노출: {name}"}
    return _fail(1, "재구매 시점인 진열품을 카드 앞쪽에 등급·현재가와 함께 안내",
                 ", ".join(sorted({x["name"] for x in eligible})[:3]))


@check("E-14", "contract", "harness", 1, problem=False)
def e14_demand_signal_health(ctx):
    """12-11: catch sunk-storage order_cost poisoning that zeroes all CORE_HOLD restock targets."""
    from harness_check import CORE_HOLD
    ds = _load("ops/demand_signal.json", {})
    rows = ds.get("rows") if isinstance(ds, dict) else None
    if not rows:
        return skip("ops/demand_signal.json rows 없음")
    bad_cost = [r for r in rows if isinstance(r.get("order_cost"), (int, float)) and r["order_cost"] > 2000]
    if bad_cost:
        mx = max(r["order_cost"] for r in bad_cost)
        return _fail(len(bad_cost), f"[S E-14 harness] demand_signal order_cost 비정상 폭증(최대 {int(mx):,}원): 매몰 보관료 제외 확인",
                     f"order_cost>2000 행 {len(bad_cost)}개 — demand_signal.py가 누적 storage를 order_cost에 합산했는지 점검")
    prof_core = []
    for r in rows:
        if r.get("sku") not in CORE_HOLD:
            continue
        med, uc = r.get("median_b"), r.get("unit_cost")
        if isinstance(med, (int, float)) and isinstance(uc, (int, float)) and (med - med // 100 - 210 - uc) > 0:
            prof_core.append(r)
    if prof_core and all((r.get("target") or 0) <= 0 for r in prof_core):
        return _fail(1, f"[S E-14 harness] 흑자 CORE_HOLD {len(prof_core)}종 target 전부 0: 매입 마비 점검",
                     ", ".join(r.get("sku", "") for r in prof_core[:5]))


@check("E-15", "contract", "memory", 2, problem=True)
def e15_memory_daily_limit(ctx):
    """12-11: catch shrunk agent_limits max_pay_per_day (<1.5M when owner allows) and memory(mode=limits) errors."""
    from hermes_loop import tail_jsonl
    now = ctx.get("now") or time.time()
    owner = _load("owner_limits.json", {})
    agent = _load("agent_limits.json", {})
    owner_day = int(owner.get("max_pay_per_day") or 0)
    agent_day = int(agent.get("max_pay_per_day") or 0)
    need = min(owner_day, 1_500_000) if owner_day else 0
    forged_at = float(_load("tools/memory/forge.json", {}).get("forged_at") or 0)
    since = max(now - 6 * 3600, forged_at)
    last_err = None
    for step in tail_jsonl(R / "logs/react.jsonl", since):
        args = step.get("args") or {}
        if step.get("ts", 0) > now or step.get("action") != "memory" or args.get("mode") != "limits":
            continue
        try:
            obs = json.loads(step.get("observation") or "{}")
        except (TypeError, ValueError):
            continue
        res = obs.get("result", obs) if isinstance(obs, dict) else {}
        if isinstance(res, dict):
            if res.get("ok") is False:
                last_err = str(res.get("error") or "error")[:80]
            elif res.get("ok") is True:
                last_err = None
    issues = []
    if need and agent_day < need:
        issues.append(f"agent max_pay_per_day={agent_day:,} < 기준 {need:,} (owner={owner_day:,})")
    if last_err:
        issues.append(f"최신 memory(mode=limits) 오류({last_err})")
    if issues:
        if last_err == "provide positive unit cost or stop_reason":
            action = "입력 누락, 도구 수정 금지. 검증한 주력 단가 restock_unit_cost 또는 실제 stop_reason. 기존 한도 인상 금지."
        else:
            action = "일일 매입 한도·limits 오류 원인 확인. 기존 한도 인상 금지. 입력 검증 후 실제 결함만 점검."
        return _fail(1, action, " · ".join(issues)
                     + ". memory mode=limits 갱신은 검증한 주력 단가 restock_unit_cost 또는 실제 stop_reason으로 1회만. "
                     "회당 단가×3, 일일 지출·손실 모두 주인과 에이전트의 기존 상한 중 낮은 값 유지. 근거 없으면 중지.")


@check("G-15", "contract", "village_radar", 2, problem=False)
def g15_village_radar_ad_quality(ctx):
    """12-11: validate village_radar forum_ad_155 length, callout-offer consistency, and no >1.05x PRICE_SHOPPED pricing."""
    from harness_check import PRICE_SHOPPED
    import village_radar as vr
    radar = _load("ops/village_radar.json", {})
    ad = str(radar.get("forum_ad_155") or "").strip()
    if not ad:
        return skip("ops/village_radar.json forum_ad_155 없음")
    issues = []
    if len(ad) > 155:
        issues.append(f"길이 초과({len(ad)}자 > 155자)")
    if "!" in ad:
        head, body = ad.split("!", 1)
        called = re.findall(r"님\s+([^,]+)", head)
        for lbl in called:
            words = next((ws for rlbl, _rx, ws in vr.INTENT_RULES if rlbl == lbl), (lbl,))
            if lbl not in body and not any(w in body for w in words):
                issues.append(f"호명 품목 '{lbl}' 본문 가격표 누락")
    else:
        body = ad
    bench = _load("benchmark.json", {}).get("top15") or []
    med_by_sku = {e.get("sku"): e.get("median_b") for e in bench if isinstance(e, dict) and e.get("sku") and e.get("median_b")}
    shopped_pats = {
        "G08f8a849": r"새청무쌀5kg\s+B ?(\d[\d,]*)",
        "Gab7c8b3d": r"계란20구\s+B ?(\d[\d,]*)",
        "G159be1f8": r"취나물\s+B ?(\d[\d,]*)",
    }
    for sku in PRICE_SHOPPED:
        pat, med = shopped_pats.get(sku), med_by_sku.get(sku)
        if not pat or not med:
            continue
        m = re.search(pat, body)
        if m:
            p = int(m.group(1).replace(",", ""))
            if p > int(med * 1.05):
                issues.append(f"{sku} 광고가 {p:,} > 시장중간가({int(med):,})×1.05")
    if issues:
        return _fail(len(issues), f"[S G-15 village_radar] 포럼 155자 광고 품질 위반 {len(issues)}건", " | ".join(issues))


@check("I-13", "loop", "harness", 2, problem=False)
def i13_forge_thrash_or_restock_drought(ctx):
    """12-11: early alarm for repeated short_forge_blocked thrash or >=2h restock drought with CORE_HOLD shortages."""
    import change_control as cc
    from harness_check import CORE_HOLD
    from hermes_loop import tail_jsonl
    now = ctx.get("now") or time.time()
    report = ctx.get("report") or {}
    issues = []
    forges = (report.get("tools") or {}).get("forges_24h") or {}
    blocked = Counter()
    for row in tail_jsonl(R / "logs/hermes-loop.jsonl", max(now - 86400, cc.CONTROL_START)):
        if row.get("kind") == "short_forge_blocked" and row.get("name"):
            blocked[row["name"]] += 1
    for tool, n in forges.items():
        if n >= 5 and blocked[tool] >= 3:
            issues.append(f"{tool} 24h forge {n}회 + short_forge_blocked {blocked[tool]}회")
    hsr = (report.get("shelf") or {}).get("hours_since_restock")
    core_short = [
        r.get("sku") or r.get("item")
        for r in (report.get("restock") or [])
        if (r.get("sku") or r.get("item")) in CORE_HOLD
        and (r.get("target_held") or 0) > (r.get("held_now") or 0)
        and "중지" not in str(r.get("verdict") or "")
    ]
    if isinstance(hsr, (int, float)) and hsr >= 2.0 and core_short:
        issues.append(f"매입 공백 {hsr:.1f}h (CORE_HOLD 부족 {len(core_short)}종: {', '.join(core_short[:4])})")
    if issues:
        return _fail(len(issues), f"[S I-13 harness] 루프 정체/매입 공백 경보: {issues[0]}", " | ".join(issues))


@check("F-12", "audit", "a2a_handler", 2)
def f12_regular_goodwill_greeting(ctx):
    """12-11: regular/returning buyers must be greeted by name ('{이름}님') and shown clear friendly 5% savings,
    never cold internal jargon like '재방문 5% 할인 적용(하한 적용 시 조정)'."""
    bp = _load("buyer_profiles.json", {}).get("buyers") or {}
    hits = []
    for r in ctx["cust"](6):
        buyer = str(r.get("buyer") or r.get("claimed_from") or "")
        reply = str(r.get("reply") or "")
        if not reply:
            continue
        prof = bp.get(buyer) if isinstance(bp, dict) else None
        is_reg = isinstance(prof, dict) and (prof.get("bought_before") or prof.get("tier") in ("regular", "returning"))
        short = buyer.split("-")[0]
        if is_reg and re.fullmatch(r"[가-힣]{2,4}", short) and f"{short}님" not in reply:
            hits.append(f"{short} 이름 인사 누락")
        elif "하한 적용 시 조정" in reply:
            hits.append(f"{short or buyer} 내부 할인 문구 노출")
    if hits:
        return _fail(
            len(hits),
            f"[S F-12 a2a_handler] 단골 호감 인사·할인 안내 미흡 {len(hits)}건",
            "구매 이력이 확인된 손님에게만 재방문 인사. 실제 할인 적용 시 결제서와 일치하는 절약액만 안내. "
            "46KB 파일이므로 recall로 멈추지 말고 바로 forge_tool {name:'a2a_handler', edits:{'logic.py':[],'test.py':[]}} 호출. "
            + " | ".join(hits[:4]),
        )


@check("F-13", "audit", "a2a_handler", 2)
def f13_trust_fee_and_kind_oos(ctx):
    """Audit what a buyer can rely on, including a precise refusal when stock is absent."""
    hits = []
    for r in ctx["cust"](6):
        text = str(r.get("text") or "")
        reply = str(r.get("reply") or "")
        if not reply:
            continue
        if "서명은 유효합니다" in reply and not any(w in text for w in ("서명", "오류", "안 맞", "유효")):
            hits.append("묻지 않은 서명 방어 문구")
        co = r.get("co") or []
        if len(co) == 1 and isinstance(co[0].get("price"), int):
            p = co[0]["price"]
            want_fee = p // 100 + 210
            m = re.search(r"구매자\s*수수료\s*([\d,]+)", reply)
            if m and int(m.group(1).replace(",", "")) != want_fee:
                hits.append(f"수수료 오차(상품가 {p} → 표시 {m.group(1)}, 실제 {want_fee})")
        if "지금 바로 가능한 주력" in reply:
            hits.append("요청과 무관한 주력 상품 광고")
        if "우선 입고 예정" in reply or "우선 입고를 검토" in reply:
            hits.append("매입 중단 중 입고 예고")
        if re.search(r"(?:5분|300초)(?:간|\s).*?(?:빼두|보류|예약)", reply):
            hits.append("실제보다 긴 보류 시간")
    if hits:
        return _fail(
            len(hits),
            f"[S F-13 a2a_handler] 신뢰 저해 문구·수수료 오차·품절 응대 {len(hits)}건",
            "① 묻지 않은 '결제할 때 buy에는… 서명은 유효합니다' 제거 ② 구매자 수수료는 300 고정 대신 price//100+210으로 계산 "
            "③ 새 보류는 180초, 기존 보류는 잔여 시간만 안내. ④ 품절 시 요청 상품별 사실만 전달. 입고 예고·무관한 추천 제외. "
            "(46KB 파일은 forge_tool {name:'a2a_handler', edits:{'logic.py':[],'test.py':[]}} 바로 호출). "
            + " | ".join(hits[:4]),
        )


@check("P-2", "audit", "stock_and_price", 2)
def p2_dynamic_expiring_warranty(ctx):
    """12-11 Wave-3 (4A): food items expiring in <24h must cap warranty_hours to min(24, max(1, int(rem_h)))
    matching ops/price_targets.json warranty_hours (#4 아마-ZONE pattern) to prevent near-expiry refund losses."""
    now = ctx["now"]
    cat = _load("public/catalog.json", {}).get("items") or []
    hits = []
    for x in cat:
        if not x.get("units") or x.get("kind") == "goods":
            continue
        exp = x.get("expires_at")
        wh = x.get("warranty_hours")
        if isinstance(exp, (int, float)) and isinstance(wh, (int, float)) and exp > now:
            rem_h = (float(exp) - float(now)) / 3600.0
            want = max(1, int(rem_h))
            if rem_h < 24.0 and wh > want:
                hits.append(f"{str(x.get('name'))[:18]}({x.get('grade')}) 남은 {rem_h:.1f}h인데 보증 {int(wh)}h→{want}h")
    if hits:
        return _fail(
            len(hits),
            f"[S P-2 stock_and_price] 만료 임박 식품(<24h) 과다 보증 {len(hits)}건",
            "stock_and_price를 edits 패치로 1회 forge해 소비기한이 24시간 미만 남은 식품은 "
            "warranty_hours = min(24, max(1, int((expires_at - now) / 3600))) (또는 ops/price_targets.json의 warranty_hours)로 "
            "동적 축소할 것(장기품·비식품은 24h 유지). " + " | ".join(hits[:4]),
        )


def run_all(now=None, ledger=(), report=None, *, market_catalog=(), market_now=None):
    now = now or time.time()
    report = report or {}
    cache = {}

    def cust(h):
        if h not in cache:
            cache[h] = _customers(now, h)
        return cache[h]
    ctx = {"now": now, "ledger": list(ledger or ()), "report": report, "cust": cust,
           "market_now": market_now if market_now is not None else now,
           "shelf_hours": {p["sku"]: p["shelf_hours"] for p in market_catalog or ()
                           if isinstance(p, dict) and p.get("sku") and p.get("shelf_hours")},
           "catalog": _load("public/catalog.json", {}).get("items") or []}
    out = []
    legacy = [("H-1", "contract", "a2a_handler", 1, True, lambda c: h1_loss_reservations(now)),
              ("H-4", "contract", "harness", 3, False, lambda c: h4_price_targets(now)),
              ("H-6", "contract", "harness", 3, False, lambda c: h6_restock_conflict(report)),
              ("B-17", "audit", "a2a_handler", 2, True, lambda c: b17_warranty_zero(now)),
              ("B-10", "audit", "a2a_handler", 2, True, lambda c: b10_buy_by_name(now)),
              ("C-9", "audit", "a2a_handler", 2, True, lambda c: c9_declined(now)),
              ("D-2", "contract", "warranty_refund", 2, True, lambda c: d2_broken_unrefunded(now, c["ledger"]))]
    for sid, kind, tool, sev, prob, fn in legacy + CHECKS:
        try:
            r = fn(ctx)
        except Exception as e:
            r = _fail(1, f"[S {sid} harness] 점검 오류 {type(e).__name__}: {e}"[:100], "")
            tool, prob = "harness", False
        row = {"id": sid, "kind": kind, "tool": tool, "sev": sev, "status": "fail" if r else "pass", "problem": bool(r) and prob}
        if r:
            row.update({k: v for k, v in r.items() if k not in ("id", "tool")})
            if row["status"] == "fail":
                row["action"] = re.sub(r"^\[S [^\]]*\]", "", row.get("action") or "").strip()
        out.append(row)
    out += replay_checks(now)
    from change_control import stamp_criteria
    stamp_criteria(out)
    out.sort(key=lambda r: (r["status"] != "fail", r["sev"], r["id"]))
    return out


def run(now=None, ledger=(), report=None):
    """Failed scenarios only."""
    return [r for r in run_all(now, ledger, report) if r["status"] == "fail"]


def problems(results):
    """Group evidence by tool and lead with the highest-priority reproducible failure. '[S<sev> <tool>]' first: the status tool
    shows 110 chars and ops/task_priority.json ranks '[S1 '/'[S2 ' above restock."""
    by = defaultdict(list)
    for r in results:
        if r["status"] == "fail" and r.get("problem"):
            by[r["tool"]].append(r)
    out = []
    selection_works = any(r["id"] == "B-19" and r["status"] == "pass" for r in results)
    for tool, rs in sorted(by.items(), key=lambda kv: min(r["sev"] for r in kv[1])):
        followups = selection_works and tool == "a2a_handler" and any(r["id"] in {"A-29", "A-30"} for r in rs)
        rs.sort(key=lambda r: (r["sev"], r["id"] not in sales_scenarios.REPAIRS,
                              not (followups and r["id"] == "A-31"), r.get("kind") != "conversation", r["id"]))
        head = rs[0]
        txt = f"[S{head['sev']} {tool}] {head['id']} {head['action']}"
        if tool == "a2a_handler":
            if followups and head["id"] == "A-31":
                txt += " / A-29·A-30·A-31 후속 문의 3건 모두 통과해야 승인, B-19 단건 선택 유지."
            txt += " / 첫 재현 실패와 같은 원인부터 한 묶음씩 수정하고 기존에 통과한 전체 진열·대화 재생 유지."
            if head["id"] in {"A-28", "A-27", "C-12"}:
                txt += " 포장 거절 A-28·A-27·C-12와 대조 A-26, 두부·계란을 거절하고 시금치를 사는 요청도 시험."
        if len(rs) > 1:
            txt += f" (+{len(rs) - 1}: " + ", ".join(r["id"] for r in rs[1:]) + ")"
        txt += " :: " + " // ".join(f"{r['id']} {r['action']}: {r.get('detail', '')}"[:900 if r is head else 420] for r in rs)
        out.append(txt)
    return out


def write(results, now=None):
    now = now or time.time()
    doc = {"at": time.strftime("%F %H:%M", time.localtime(now)),
           "summary": dict(Counter(r["status"] for r in results)), "results": results}
    tmp = R / "ops" / "scenario_check.json.tmp"
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(R / "ops" / "scenario_check.json")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--card-price-probe":
        print(json.dumps(_card_price_probe(sys.argv[2]), ensure_ascii=False))
        sys.exit(0)
    res = run_all(report=_load("harness_check.json", {}))
    print(dict(Counter(r["status"] for r in res)))
    for r in res:
        print(f"{r['status']:5} {r['id']:5} sev{r['sev']} {r['tool']:16} {(r.get('action') or r.get('detail') or '')[:90]}")
