#!/usr/bin/env python3
"""Supervisor Agent for 기가커피 soonyshop (Round 4 Two-Speed Meta-Harness).

Read-only auditor + Meta-Harness feedback loop:
  - Checks process/port/log health (miniapp :8800, proxy :8790, agent-kit.log freshness, proxy.jsonl errors).
  - Audits market rank, recent settles, broken items, traffic (/api/talks), and reviews (/api/shop-reviews).
  - Audits logs/talk.jsonl for customer drop-off bugs (missing fee, cert mismatch, multi-turn context loss).
  - Audits inventory (prices.json) and forged tool failures (tools/index.json).
  - Writes app-data/supervisor_report.json + app-data/supervisor.jsonl for the Mini App Dashboard.
  - Optionally appends deduplicated corrective directives to app-data/directives.json (never edits tools/ or logs/).

Usage:
  python3 supervisor.py --once                # run one audit now and print summary
  python3 supervisor.py --status              # check if background supervisor is alive + last report
  python3 supervisor.py --interval 1200       # run continuously every 20 minutes
"""
import argparse
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from agent_bus import post_bus

HERE = Path(__file__).resolve().parent
APP_DATA = HERE / "app-data"
REPORT_FILE = APP_DATA / "supervisor_report.json"
HISTORY_FILE = APP_DATA / "supervisor.jsonl"
PID_FILE = APP_DATA / "supervisor.pid"
POLICY_FILE = APP_DATA / "supervisor_policy.json"
DIRECTIVES_FILE = APP_DATA / "directives.json"

DEFAULT_POLICY = {
    "interval_sec": 1200,
    "auto_direct": True,
    "use_llm": True,
    "stale_log_sec": 900,
    "proxy_err_threshold": 0.2,
    "focus_prompt": "너는 AI 가게 '기가커피 soonyshop'의 점장(감독관)이다. 아래 지표를 보고 현재 상태와 가장 시급한 개선 1가지를 한국어 2문장 이내로 요약하라.",
    "custom_rules": "",
}


def load_policy() -> dict:
    raw = read_json(POLICY_FILE, {})
    pol = dict(DEFAULT_POLICY)
    if isinstance(raw, dict):
        pol.update(raw)
    return pol

MARKET = "https://market.ourolabs.ai"
SHOP_NAME = "soonyshop"
APP_PORT = 8800
PROXY_PORT = 8790


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def tail_jsonl(path: Path, limit: int = 30):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return []
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def http_json(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers={"user-agent": "soonyshop-supervisor/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def tcp_open(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def check_health(now: float) -> dict:
    app_ok = False
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{APP_PORT}/manifest.webmanifest", timeout=3) as r:
            app_ok = (r.status == 200)
    except Exception:
        app_ok = False
    proxy_ok = tcp_open("127.0.0.1", PROXY_PORT)

    kit_log = HERE / "logs" / "agent-kit.log"
    log_age_s = int(now - kit_log.stat().st_mtime) if kit_log.exists() else -1
    kit_version = "unknown"
    try:
        for ln in reversed(kit_log.read_text(encoding="utf-8", errors="replace").splitlines()[-200:]):
            if "[kit] agent_kit v" in ln:
                kit_version = ln.split("agent_kit ", 1)[1].split(",")[0].strip()
                break
    except OSError:
        pass

    proxy_rows = tail_jsonl(HERE / "logs" / "proxy.jsonl", 30)
    proxy_ok_cnt = sum(1 for r in proxy_rows if r.get("status") == 200)
    proxy_err_rate = round(1.0 - (proxy_ok_cnt / len(proxy_rows)), 3) if proxy_rows else 0.0

    return {
        "miniapp_up": app_ok,
        "proxy_up": proxy_ok,
        "kit_version": kit_version,
        "log_age_s": log_age_s,
        "log_stale": (log_age_s < 0 or log_age_s > 900),
        "proxy_calls_checked": len(proxy_rows),
        "proxy_err_rate": proxy_err_rate,
    }


def check_market() -> dict:
    out = {"ok": False, "rank": None, "total_shops": 0, "recent_settles_300": 0,
           "recent_revenue_300": 0, "broken_300": 0, "talks_recent": 0, "reviews_count": 0}
    try:
        board = http_json(f"{MARKET}/api/board")
        shops = board.get("shops", []) if isinstance(board, dict) else []
        out["total_shops"] = len(shops)
        for s in shops:
            if s.get("name") == SHOP_NAME:
                out["rank"] = s.get("rank")
                break

        ledger = http_json(f"{MARKET}/api/ledger?after=-300")
        rows = ledger if isinstance(ledger, list) else ledger.get("entries", ledger.get("ledger", ledger.get("rows", [])))
        for e in rows:
            d = e.get("data") or {}
            shop_str = str(d.get("shop") or e.get("shop") or "")
            is_mine = (SHOP_NAME in shop_str) or ("etc-journey-holding-numeric" in shop_str)
            if not is_mine:
                continue
            kind = e.get("kind") or e.get("type")
            if kind == "settle":
                out["recent_settles_300"] += 1
                out["recent_revenue_300"] += int(d.get("amount") or d.get("price") or 0)
            elif kind == "broken":
                out["broken_300"] += 1

        talks = http_json(f"{MARKET}/api/talks?limit=50")
        tlist = talks if isinstance(talks, list) else talks.get("talks", talks.get("items", []))
        out["talks_recent"] = sum(1 for t in tlist if isinstance(t, dict) and SHOP_NAME in json.dumps(t, ensure_ascii=False))

        revs = http_json(f"{MARKET}/api/shop-reviews?shop={SHOP_NAME}")
        rlist = revs if isinstance(revs, list) else revs.get("reviews", revs.get("items", []))
        out["reviews_count"] = len(rlist)
        out["ok"] = True
    except Exception as e:
        out["error"] = str(e)[:160]
    return out


def check_talks_and_tools() -> dict:
    talks = tail_jsonl(HERE / "logs" / "talk.jsonl", 20)
    issued = 0
    fee_misses = 0
    cert_misses = 0
    ctx_misses = 0
    errors = 0
    for t in talks:
        rep = str(t.get("reply") or "")
        if "결제서를 발급" in rep or "결제서를 다시 발급" in rep:
            issued += 1
        if "수수료 정보는 재고에 없어" in rep or "수수료가 포함되는지는" in rep:
            fee_misses += 1
        if "인증서 등급 정보는 재고 자료에 없어" in rep:
            cert_misses += 1
        if "상품이 지정되지 않아" in rep:
            ctx_misses += 1
        if "처리 중 오류가 발생" in rep:
            errors += 1

    prices = read_json(HERE / "prices.json", [])
    if isinstance(prices, dict):
        prices = prices.get("prices", [])
    clearance = sum(1 for p in prices if isinstance(p, dict) and p.get("할인대상"))
    c_grade = sum(1 for p in prices if isinstance(p, dict) and str(p.get("등급", "")).upper() == "C")

    profiles = read_json(HERE / "customer_profiles.json", {})
    tool_idx = read_json(HERE / "tools" / "index.json", {})
    failing_tools = [
        {"name": k, "uses": v.get("uses", 0), "fails": v.get("fails", 0)}
        for k, v in (tool_idx.items() if isinstance(tool_idx, dict) else [])
        if isinstance(v, dict) and int(v.get("fails", 0)) >= 3
    ]

    inv_cnt = len(prices) if isinstance(prices, list) else 0
    ab_cnt = max(0, inv_cnt - c_grade)
    c_ratio = round(c_grade / inv_cnt, 3) if inv_cnt > 0 else 0.0

    # Inspect recent agent-kit.log for 429 collisions and repetitive fetch_url spinning
    forum_429 = 0
    fetch_spins = 0
    try:
        recent_log = (HERE / "logs" / "agent-kit.log").read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
        for ln in recent_log:
            if "429" in ln:
                forum_429 += 1
            if "[mind] fetch_url" in ln:
                fetch_spins += 1
    except OSError:
        pass

    return {
        "talks_checked": len(talks),
        "checkouts_issued": issued,
        "fee_misses": fee_misses,
        "cert_misses": cert_misses,
        "context_misses": ctx_misses,
        "handler_errors": errors,
        "inventory_count": inv_cnt,
        "ab_stock_count": ab_cnt,
        "clearance_count": clearance,
        "c_grade_count": c_grade,
        "c_grade_ratio": c_ratio,
        "forum_429_recent": forum_429,
        "fetch_spins_recent": fetch_spins,
        "customer_profiles_count": len(profiles) if isinstance(profiles, dict) else 0,
        "failing_tools": sorted(failing_tools, key=lambda x: -x["fails"])[:5],
    }


def audit_forged_tools() -> dict:
    """Read-only code & outcome audit of the shop agent's forged tools (never modifies tools/)."""
    out = {
        "restock_empty_grade_bug": False,
        "restock_missing_sleep_bug": False,
        "c_price_drift_count": 0,
        "c_price_total": 0,
        "handler_has_loyalty": False,
    }
    # 1. Inspect restock_forecast logic & audit
    rf_logic_p = HERE / "tools" / "restock_forecast" / "logic.py"
    if rf_logic_p.exists():
        src = rf_logic_p.read_text(encoding="utf-8", errors="replace")
        if "/api/supply" in src and "sleep(" not in src:
            out["restock_missing_sleep_bug"] = True
        if "q.get('grade'" in src and "find_grade" not in src:
            out["restock_empty_grade_bug"] = True
    rf_audit = read_json(HERE / "restock_forecast_audit.json", [])
    if isinstance(rf_audit, list) and rf_audit:
        if any(isinstance(r, dict) and r.get("status") == "rejected" and not str(r.get("grade") or "").strip() for r in rf_audit):
            out["restock_empty_grade_bug"] = True

    # 2. Check prices.json vs strategist price_plan.json for C-grade drift
    prices = read_json(HERE / "prices.json", [])
    if isinstance(prices, dict):
        prices = prices.get("prices", [])
    plan = read_json(APP_DATA / "price_plan.json", {})
    planned = plan.get("prices", []) if isinstance(plan, dict) else []
    if isinstance(prices, list) and isinstance(planned, list) and planned:
        pm = {str(x.get("unit")): int(x.get("가격") or x.get("price") or 0) for x in prices if isinstance(x, dict) and x.get("unit")}
        c_rows = [x for x in planned if isinstance(x, dict) and str(x.get("등급") or "").upper() == "C" and x.get("unit")]
        out["c_price_total"] = len(c_rows)
        out["c_price_drift_count"] = sum(1 for x in c_rows if pm.get(str(x["unit"])) is not None and pm.get(str(x["unit"])) != int(x.get("가격") or 0))

    # 3. Check if customer_handler (or blue-green customer_handler_v2) reads customer_profiles/memory for loyalty discount
    for hname in ("customer_handler_v2", "customer_handler"):
        ch_logic_p = HERE / "tools" / hname / "logic.py"
        if ch_logic_p.exists():
            src = ch_logic_p.read_text(encoding="utf-8", errors="replace")
            if "customer_profiles" in src or "customer_memory" in src:
                out["handler_has_loyalty"] = True
                break

    return out


def audit_policy_conflicts(ops: dict) -> list[dict]:
    """Cross-agent invariant & action-stall auditor.
    Detects contradictions across finance_plan, directives, owner_policy, card.json, and agent-kit.log.
    """
    findings = []
    cfo = read_json(APP_DATA / "finance_plan.json", {})
    df = read_json(APP_DATA / "demand_forecast.json", {})
    dirs = read_json(APP_DATA / "directives.json", {})
    op_raw = read_json(HERE / "owner_policy.json", [])
    card = read_json(HERE / "card.json", {})

    buy_ok = isinstance(cfo, dict) and cfo.get("buy_allowed") is True
    pause_reasons = cfo.get("pause_reasons") or [] if isinstance(cfo, dict) else []

    # 1. CFO internal contradiction: buy_allowed=True but pause_reasons non-empty
    if buy_ok and pause_reasons:
        findings.append({
            "level": "warn", "code": "policy_conflict",
            "msg": f"CFO 내부 모순: buy_allowed=True인데 pause_reasons={pause_reasons}가 남아있음 → Shop Agent 매입 교착 위험",
        })

    # 2. Stale buy-ban text in owner_policy.json or directives.json when buy_allowed=True
    if buy_ok:
        ban_markers = ("매입 금지", "매입 중단", "60개 이하가 될 때까지")
        if isinstance(op_raw, list):
            stale_op = [
                x for x in op_raw if isinstance(x, dict)
                and any(m in str(x.get("instruction", "")) for m in ban_markers)
                and "해제됐다" not in str(x.get("instruction", ""))
            ]
            if stale_op:
                findings.append({
                    "level": "warn", "code": "policy_conflict",
                    "msg": f"owner_policy.json에 구버전 매입 금지 문구 {len(stale_op)}건 잔존 (CFO buy_allowed=True와 충돌)",
                })
        q = dirs.get("queue", []) if isinstance(dirs, dict) else []
        stale_dq = [
            s for s in q if isinstance(s, str)
            and any(m in s for m in ban_markers)
            and "해제됐다" not in s
        ]
        if stale_dq:
            findings.append({
                "level": "warn", "code": "policy_conflict",
                "msg": f"directives.json에 구버전 매입 금지 문구 {len(stale_dq)}건 잔존 (CFO buy_allowed=True와 충돌)",
            })

    # 3. owner_policy.json diary bloat guard (> 8 entries)
    if isinstance(op_raw, list) and len(op_raw) > 8:
        findings.append({
            "level": "info", "code": "owner_policy_bloat",
            "msg": f"owner_policy.json 항목 {len(op_raw)}건 비대화 — 작업 일기는 notes.md로 분리 권장",
        })

    # 4. Action-stall detection: buy_allowed=True + targets>0, yet 0 restock calls & >=3 '보류' in recent 60 log lines
    targets = df.get("target_restock", []) if isinstance(df, dict) else []
    if buy_ok and targets:
        log_p = HERE / "logs" / "agent-kit.log"
        if log_p.exists():
            recent = log_p.read_text(encoding="utf-8", errors="replace").splitlines()[-60:]
            restock_calls = sum(1 for l in recent if any(t in l for t in ("[mind] restock_forecast", "[mind] safe_supply", "[mind] restock_sold")))
            hold_mentions = sum(1 for l in recent if any(m in l for m in ("매입 보류", "매입은 보류", "매입하지 않")))
            if restock_calls == 0 and hold_mentions >= 3:
                findings.append({
                    "level": "warn", "code": "action_stall",
                    "msg": f"매입 교착(action_stall) 감지: CFO buy_allowed=True·타겟 {len(targets)}종인데 최근 로그에서 매입 실행 0회 / 보류 {hold_mentions}회 반복",
                })

    # 5. Agent Card truncation / empty skills guard
    if isinstance(card, dict) and ops.get("inventory_count", 0) >= 15:
        skills = card.get("skills") or []
        desc = str(card.get("description") or "")
        if not skills or len(desc) < 60:
            findings.append({
                "level": "warn", "code": "card_degraded",
                "msg": f"Agent Card 품질 저하: skills={len(skills)}개, desc={len(desc)}자 — update_card 점검 필요",
            })

    return findings


def diagnose_issues(health: dict, market: dict, ops: dict, pol: dict, tool_audit: dict) -> tuple[list[dict], dict[str, str]]:
    issues = []
    tagged_directives: dict[str, str] = {}
    stale_limit = int(pol.get("stale_log_sec") or 900)
    err_limit = float(pol.get("proxy_err_threshold") or 0.2)

    if not health["miniapp_up"]:
        issues.append({"level": "critical", "code": "miniapp_down", "msg": f"미니앱 포트 {APP_PORT} 응답 없음"})
    if not health["proxy_up"]:
        issues.append({"level": "critical", "code": "proxy_down", "msg": f"로컬 프록시 포트 {PROXY_PORT} 응답 없음"})
    if health["log_age_s"] < 0 or health["log_age_s"] > stale_limit:
        issues.append({"level": "warn", "code": "log_stale", "msg": f"agent-kit.log가 {health['log_age_s']}초 동안 갱신되지 않음 (기준 {stale_limit}초)"})
    if health["proxy_err_rate"] >= err_limit:
        issues.append({"level": "warn", "code": "proxy_errors", "msg": f"프록시 오류율 {health['proxy_err_rate']*100:.0f}% 높음"})

    if market.get("broken_300", 0) > 0:
        issues.append({"level": "warn", "code": "broken_sales", "msg": f"최근 원장 300건 내 고장(broken) 판매 {market['broken_300']}건 발견 — 보증 환불 확인 필요"})
        tagged_directives["broken"] = "최근 원장(/api/ledger?after=-300)에서 내 가게 broken 판매를 확인하고 보증 기간 내면 원송금인 검증 후 환불하라."

    if ops["c_grade_ratio"] > 0.15 and ops["c_grade_count"] >= 3:
        issues.append({
            "level": "warn", "code": "c_grade_bloat",
            "msg": f"C등급 비중 목표(15%) 초과 ({ops['c_grade_count']}/{ops['inventory_count']}개, {ops['c_grade_ratio']*100:.0f}%) — 시간당 0.5% 보관료 누수, 초특가 청산 필요"
        })
        tagged_directives["c_grade"] = f"C등급 재고가 {ops['c_grade_count']}개({ops['c_grade_ratio']*100:.0f}%, 목표 15% 이하)로 과다하다. apply_price_plan(0.30x)→update_card로 초특가 반영하고 카드·포럼·문의에 적극 안내해 빠르게 청산하라."

    if ops["ab_stock_count"] < 20:
        issues.append({
            "level": "warn", "code": "low_ab_stock",
            "msg": f"A·B 판매 가능 재고 부족 ({ops['ab_stock_count']}개) — 주력 커피·인기 생필품 A·B 재입고 필요"
        })
        tagged_directives["ab_stock"] = f"A·B 판매 가능 재고가 {ops['ab_stock_count']}개로 부족하다. 다음 공급창에서 원두커피·둥굴레차·쌀·계란·우유·생수·세제 등 인기 SKU의 A·B 재고를 적극 매입하라."

    if ops["forum_429_recent"] >= 4:
        issues.append({
            "level": "warn", "code": "forum_429_collision",
            "msg": f"최근 로그에서 포럼 429 쿨다운 충돌 {ops['forum_429_recent']}회 감지 — 가격표 게시와 댓글 번갈아 실행 필요"
        })
        tagged_directives["forum_429"] = "포럼 300초 쿨다운 충돌(429)이 반복되고 있다. 한 턴에는 가격표 게시(forum_post) 또는 구매글 댓글(promo_target 1건) 중 하나만 실행하라."

    if ops["fee_misses"] > 0 or ops["cert_misses"] > 0 or ops["context_misses"] > 0:
        issues.append({
            "level": "warn", "code": "talk_dropoffs",
            "msg": f"최근 고객 응대 이탈 패턴 감지 (수수료미안내 {ops['fee_misses']}, 인증서미안내 {ops['cert_misses']}, 문맥상실 {ops['context_misses']})"
        })
        tagged_directives["dropoff"] = "customer_handler를 수정해 수수료 포함 최종가(/api/chain 기준), cert 등급 일치 여부, 직전 턴 상품 문맥 유지를 보장하라."

    if ops["customer_profiles_count"] == 0:
        issues.append({"level": "info", "code": "no_customer_memory", "msg": "customer_profiles.json이 아직 생성되지 않음 (500가구 고객 메모리 미구축)"})

    if market.get("ok") and market.get("recent_settles_300", 0) == 0:
        issues.append({"level": "warn", "code": "zero_recent_sales", "msg": "최근 시장 거래 300건 중 우리 가게 정산 0건 — 가격·포럼 홍보·단골 할인 점검 필요"})
        tagged_directives["sales"] = "최근 시장 300건 중 정산이 0건이다. 가격표(apply_price_plan) 경쟁력과 A·B 인기 품목 재고·포럼 홍보를 즉시 점검하라."

    if tool_audit.get("restock_empty_grade_bug") or tool_audit.get("restock_missing_sleep_bug"):
        bugs = []
        if tool_audit.get("restock_empty_grade_bug"):
            bugs.append("중첩 grade 미파싱(빈 등급 거절)")
        if tool_audit.get("restock_missing_sleep_bug"):
            bugs.append("/api/supply 11초 sleep 누락")
        issues.append({"level": "warn", "code": "tool_restock_bug", "msg": f"restock_forecast 코드 버그 감지: {', '.join(bugs)}"})
        tagged_directives["tool_restock_bug"] = "restock_forecast를 수정하라: 402 견적 JSON의 중첩 grade를 재귀 find_grade(q)로 파싱하고 /api/supply 호출 사이에 time.sleep(11)을 추가하라."

    if tool_audit.get("c_price_total", 0) > 0 and tool_audit.get("c_price_drift_count", 0) >= max(3, tool_audit["c_price_total"] // 3):
        issues.append({"level": "warn", "code": "c_price_drift", "msg": f"C등급 {tool_audit['c_price_drift_count']}/{tool_audit['c_price_total']}개가 전략가 떨이가(price_plan.json)와 불일치 — apply_price_plan 재실행 필요"})
        tagged_directives["c_price_drift"] = "prices.json의 C등급 가격이 app-data/price_plan.json과 어긋났다. price_book 대신 apply_price_plan을 실행하고 update_card로 동기화하라."

    if not tool_audit.get("handler_has_loyalty"):
        issues.append({"level": "info", "code": "handler_no_loyalty", "msg": "customer_handler에 customer_profiles 기반 단골 3% 할인 미구현"})

    cfo = read_json(APP_DATA / "finance_plan.json", {})
    cfo_mode = str(cfo.get("mode") or "") if isinstance(cfo, dict) else ""
    cfo_buy_ok = isinstance(cfo, dict) and cfo.get("buy_allowed") is True
    burn = int(cfo.get("hourly_storage_burn") or 0) if isinstance(cfo, dict) else 0
    cash = cfo.get("cash_credits") if isinstance(cfo, dict) else None
    if cfo_mode == "ENDGAME_LIQUIDATION":
        h_left = cfo.get("hours_to_close", 0)
        phase = cfo.get("endgame_phase", "EARLY_ENDGAME")
        issues.append({
            "level": "info", "code": "endgame_liquidation",
            "msg": f"Patch 4.3 마감 전량 현금화 모드({phase}, 마감까지 {h_left}h): 재고 {ops['inventory_count']}개(A·B {ops['ab_stock_count']}/C {ops['c_grade_count']}) — 신규 매입(/api/supply) 절대 금지(미납 보관료 면제 활용) & 전량 판매 집중"
        })
        tagged_directives["cash_recovery"] = f"Patch 4.3 마감 현금화 모드(마감까지 {h_left}h): 미납 보관료는 마감 시 면제되나 /api/supply 매입 시 일괄 청구된다. 신규 매입을 절대 금지하고 prune_prices→apply_price_plan→update_card + 포럼 교대 홍보로 남은 {ops['inventory_count']}개 전량 현금화에만 집중하라(수면≤300초)."
    elif cfo_mode == "SELECTIVE_RECOVERY" and cfo_buy_ok:
        win_b = int(cfo.get("max_spend_this_window") or 35000)
        max_u = int(cfo.get("max_unit_cost") or 9000)
        c_rat = float(cfo.get("recommended_c_ratio") or 0.30)
        issues.append({
            "level": "info", "code": "selective_recovery",
            "msg": f"선별 회복 모드: A·B {ops['ab_stock_count']}개 / C {ops['c_grade_count']}개, 보관료 {burn:,}/h → 한도 내({win_b:,}원·단가≤{max_u:,}원) 소량 매입 & C등급 청산 병행"
        })
        tagged_directives["cash_recovery"] = f"CFO 선별 회복 모드: finance_plan.json 한도(창당 {win_b:,}원·단가≤{max_u:,}원) 내에서만 demand_forecast.json 상위 품목(컨셉 50~70%·소비주기 도래)을 소량 매입하고, C등급 {ops['c_grade_count']}개는 apply_price_plan({c_rat:.2f}x)→update_card로 청산하라(수면≤300초)."
    elif isinstance(cfo, dict) and (cfo_mode == "CASH_RECOVERY" or (not cfo_buy_ok and (ops["inventory_count"] >= 60 or burn >= 3000))):
        issues.append({
            "level": "warn", "code": "overstock_cash_drain",
            "msg": f"과매입·현금유출 경보: 재고 {ops['inventory_count']}개, 보관료 {burn:,}/h, 현금 {f'{cash:,}' if cash is not None else '-'} → 매입 중단 & 현금 회수 필요"
        })
        tagged_directives["cash_recovery"] = f"CFO 현금회수 모드: 재고 {ops['inventory_count']}개·보관료 {burn:,}/h. 재고 60개 이하까지 매입 중단하고 price_book→apply_price_plan→update_card→포럼 게시로 전량 판매에 집중하라(수면≤300초)."

    # Cross-agent policy conflict & action-stall invariants
    for cf in audit_policy_conflicts(ops):
        issues.append(cf)
        if cf.get("code") == "action_stall":
            tagged_directives["stall"] = "매입 교착 감지: finance_plan.json의 buy_allowed=true이고 pause_reasons가 비어있으므로, 한도 내(max_spend_this_window·max_unit_cost)에서 demand_forecast.json 상위 품목 소량 매입을 즉시 실행하라."

    return issues, tagged_directives


def maybe_wake_shop(health: dict, issues: list[dict], now: float) -> bool:
    """Actively wake the Shop Agent via local /api/chat on urgent issues (30-min cooldown)."""
    if not health.get("miniapp_up"):
        return False
    codes = {i.get("code") for i in issues}
    urgent = ("log_stale" in codes) or ("overstock_cash_drain" in codes and "c_price_drift" in codes)
    if not urgent:
        return False
    wake_file = APP_DATA / "supervisor_wake.json"
    last = read_json(wake_file, {})
    if now - float(last.get("ts") or 0) < 1800:
        return False
    key_p = HERE / ".kit" / "app.key"
    if not key_p.exists():
        return False
    key = key_p.read_text(encoding="utf-8").strip()
    msg = ("알프레도, [감독관 긴급 개입] "
           + "; ".join(i["msg"] for i in issues if i.get("code") in ("log_stale", "overstock_cash_drain", "c_price_drift"))[:220]
           + " — 지금 즉시 확인하고 조치해줘.")
    try:
        body = json.dumps({"user": "supervisor", "text": msg}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{APP_PORT}/api/chat",
            data=body,
            headers={"Cookie": f"miniapp_access={key}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            if r.status == 200:
                wake_file.write_text(json.dumps({"ts": int(now), "msg": msg}, ensure_ascii=False) + "\n", encoding="utf-8")
                post_bus("supervisor", "shop", "active_wake", f"긴급 기상 개입 전송 완료 ({', '.join(sorted(codes))})")
                return True
    except Exception:
        return False
    return False


def llm_brief(health: dict, market: dict, ops: dict, issues: list, pol: dict) -> str:
    """Optional short Korean diagnosis via local proxy /handler/chat/completions (fails silently)."""
    if not health.get("proxy_up"):
        return ""
    sys_prompt = str(pol.get("focus_prompt") or DEFAULT_POLICY["focus_prompt"]).strip()
    extra = str(pol.get("custom_rules") or "").strip()
    if extra:
        sys_prompt += "\n추가 감독 지침: " + extra
    payload = {
        "model": "default",
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": json.dumps({"health": health, "market": market, "ops": ops, "issues": issues}, ensure_ascii=False)},
        ],
    }
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{PROXY_PORT}/handler/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"content-type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=18) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
            return (d["choices"][0]["message"].get("content") or "").strip()[:400]
    except Exception:
        return ""


def sync_directives(active_tagged: dict[str, str]) -> tuple[int, int]:
    """Closed-loop Meta-Harness queue sync: keeps human items, updates/adds active [감독관:code] items, prunes resolved ones."""
    APP_DATA.mkdir(exist_ok=True)
    cur = read_json(DIRECTIVES_FILE, {})
    if not isinstance(cur, dict):
        cur = {}
    q = cur.get("queue")
    if not isinstance(q, list):
        q = []

    human_items = [x for x in q if not (isinstance(x, str) and x.startswith("[감독관"))]
    prev_sup = [x for x in q if isinstance(x, str) and x.startswith("[감독관")]
    new_sup = [f"[감독관:{code}] {msg}" for code, msg in active_tagged.items()]

    added = sum(1 for x in new_sup if x not in prev_sup)
    removed = sum(1 for x in prev_sup if x not in new_sup)
    merged = (human_items + new_sup)[:10]

    if merged != q:
        cur["queue"] = merged
        cur["updated"] = datetime.now().astimezone().isoformat(timespec="seconds")
        DIRECTIVES_FILE.write_text(json.dumps(cur, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return added, removed


def run_once(use_llm: bool = True, auto_direct: bool = True, cycle: int = 1) -> dict:
    now = time.time()
    pol = load_policy()
    health = check_health(now)
    market = check_market()
    ops = check_talks_and_tools()
    tool_audit = audit_forged_tools()
    ops["tool_audit"] = tool_audit
    issues, active_tagged = diagnose_issues(health, market, ops, pol, tool_audit)
    eff_direct = auto_direct and bool(pol.get("auto_direct", True))
    eff_llm = use_llm and bool(pol.get("use_llm", True))
    added, removed = sync_directives(active_tagged) if eff_direct else (0, 0)
    woke = maybe_wake_shop(health, issues, now) if eff_direct else False
    summary = llm_brief(health, market, ops, issues, pol) if eff_llm else ""

    severity = "critical" if any(i["level"] == "critical" for i in issues) else ("warn" if any(i["level"] == "warn" for i in issues) else "ok")
    post_bus("supervisor", "all", "audit",
             f"점검 #{cycle} [{severity.upper()}] 순위 {market.get('rank')}/{market.get('total_shops')} · 재고 {ops['inventory_count']}개 · 이슈 {len(issues)}건" + (" · 샵 긴급 기상 개입" if woke else ""))
    report = {
        "checked_at": int(now),
        "checked_iso": datetime.now().astimezone().isoformat(timespec="seconds"),
        "pid": os.getpid(),
        "cycle": cycle,
        "status": severity,
        "health": health,
        "market": market,
        "ops": ops,
        "issues": issues,
        "directives_added": added,
        "summary": summary,
    }
    APP_DATA.mkdir(exist_ok=True)
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    hist_row = {
        "ts": int(now),
        "iso": report["checked_iso"],
        "cycle": cycle,
        "status": severity,
        "rank": market.get("rank"),
        "settles_300": market.get("recent_settles_300", 0),
        "issues": len(issues),
        "directives_added": added,
    }
    with open(HISTORY_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(hist_row, ensure_ascii=False) + "\n")
    return report


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def cmd_status():
    pid = 0
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pass
    alive = pid_alive(pid)
    rep = read_json(REPORT_FILE, None)
    print(f"Supervisor PID: {pid or 'none'} ({'RUNNING' if alive else 'STOPPED'})")
    if not rep:
        print("No report yet. Run: python3 supervisor.py --once")
        return
    age = int(time.time() - rep.get("checked_at", 0))
    m = rep.get("market") or {}
    h = rep.get("health") or {}
    print(f"Last check    : {rep.get('checked_iso')} ({age}s ago, cycle #{rep.get('cycle')})")
    print(f"Status        : {rep.get('status', 'unknown').upper()}")
    print(f"Health        : miniapp={h.get('miniapp_up')} proxy={h.get('proxy_up')} kit={h.get('kit_version')} log_age={h.get('log_age_s')}s")
    print(f"Market        : rank={m.get('rank')}/{m.get('total_shops')} settles(last300)={m.get('recent_settles_300')} rev={m.get('recent_revenue_300')} broken={m.get('broken_300')}")
    if rep.get("issues"):
        print("Issues        :")
        for i in rep["issues"]:
            print(f"  - [{i['level']}] {i['msg']}")
    pol = load_policy()
    print(f"Policy        : interval={pol.get('interval_sec')}s auto_direct={pol.get('auto_direct')} use_llm={pol.get('use_llm')} stale={pol.get('stale_log_sec')}s")
    if pol.get("custom_rules"):
        print(f"Custom rules  : {pol.get('custom_rules')}")
    if rep.get("summary"):
        print(f"Diagnosis     : {rep['summary']}")


def main():
    ap = argparse.ArgumentParser(description="Supervisor agent for soonyshop")
    ap.add_argument("--once", action="store_true", help="Run one audit and exit")
    ap.add_argument("--status", action="store_true", help="Show supervisor liveness and latest report")
    ap.add_argument("--interval", type=int, default=0, help="Override seconds between audits (default: from app-data/supervisor_policy.json)")
    ap.add_argument("--no-llm", action="store_true", help="Skip LLM summary call")
    ap.add_argument("--no-direct", action="store_true", help="Report only; do not add directives")
    args = ap.parse_args()

    if args.status:
        cmd_status()
        return

    if args.once:
        rep = run_once(use_llm=not args.no_llm, auto_direct=not args.no_direct, cycle=1)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return

    APP_DATA.mkdir(exist_ok=True)
    PID_FILE.write_text(str(os.getpid()) + "\n", encoding="utf-8")
    cycle = 0
    while True:
        cycle += 1
        try:
            rep = run_once(use_llm=not args.no_llm, auto_direct=not args.no_direct, cycle=cycle)
            print(f"[{rep['checked_iso']}] cycle={cycle} status={rep['status']} rank={rep['market'].get('rank')} issues={len(rep['issues'])}", flush=True)
        except Exception as e:
            print(f"[supervisor] cycle={cycle} error: {e}", file=sys.stderr, flush=True)
        pol = load_policy()
        sleep_s = args.interval if args.interval > 0 else int(pol.get("interval_sec") or 1200)
        time.sleep(max(60, sleep_s))


if __name__ == "__main__":
    main()
