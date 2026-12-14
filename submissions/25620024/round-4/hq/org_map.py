#!/usr/bin/env python3
"""HQ 감사팀: the shop's wiring as data (app/org.json), with the age of every data file. Code only, in the 20-minute run.

    python org_map.py --dir <round-4 dir>

The shop is a loop, not a tree: sense -> diagnose -> stock -> serve -> reputation -> sense again. Each box below is
a real file or service; each link is a real data file one box writes and another reads. A link whose file is older
than it should be is 'stale' (metrics.py turns that into an alarm), so the map doubles as a fault detector. What is
planned and not built is 'planned'; what belongs to the outside world, where we cannot write, is 'outside'.
Nothing here is drawn from a plan: when the code changes, this file changes.
"""
import argparse, json, os, time
from pathlib import Path

ZONES = [
 {"id": "sense", "title": "감지", "who": "마케팅팀 · 리뷰팀 · 감사팀 (코드, 20분)", "kpi": "needs",
  "boxes": [["marketing_prices.py", "코드 · 20분", "시세표, 상품 DB, 다른 가게 게시글, 매입 계획"],
            ["review_team.py", "코드 · 20분", "손님 글 → 회원 DB, 니즈 장부, 케어 메모, 답글 대상"],
            ["metrics.py", "코드 · 20분", "지표 한 줄, 경보 8종, 점장별 성과"],
            ["live (응대 도구)", "코드 · 손님 방문마다", "문의 기록, 없던 품목 기록"]]},
 {"id": "diagnose", "title": "이해·진단", "who": "컨설팅 (Codex, 3시간 + 경보 시 2시간에 한 번)", "kpi": "verdicts",
  "boxes": [["consult.py", "Codex · 3시간, 경보", "제안 최대 3개: 종류(레버·도구·정책·본사 코드)와 판정할 숫자 하나"],
            ["apply.py", "코드 · 20분", "레버 적용, 도구 실행 확인, 3시간 뒤 판정, 실패하면 되돌리기"]]},
 {"id": "stock", "title": "상품", "who": "SCM (코드 계획 + 지점장 실행)", "kpi": "plan",
  "boxes": [["buy_plan (marketing_prices.py)", "코드 · 20분", "팔린 만큼 보충, 니즈 시험 매입, 행사 전 깊이"],
            ["supply_bell.py", "코드 · 도매 창마다", "지점장에게 '지금 매입' 알림"],
            ["supply (지점장 도구)", "지점장 · 도매 창", "송금 전 검사 4가지 후 매입"]]},
 {"id": "serve", "title": "상호작용", "who": "점장1(Codex)·점장2(Claude) · 지점장(모델 데스크)", "kpi": "answers",
  "boxes": [["shopagent + 작은 도구 20개", "규칙 → 점장 모델 → 정해진 틀 · 손님 방문마다", "견적, 5분 예약, 결제서 하나"],
            ["amazone-clerk / clerk2", "서비스 · 상시", "점장1 :9001, 점장2 :9002"],
            ["forumpost (지점장)", "지점장 · 6분", "재고 글, 못 구한 손님에게 답글, 사과·환불 안내"],
            ["care · unsettledrefund (지점장 도구)", "지점장 · 요청 시", "환불 판정과 송금"]]},
 {"id": "reputation", "title": "평판 (바깥 세계)", "who": "손님 에이전트: 우리는 응대 경험으로만 들어간다", "kpi": "repeat",
  "boxes": [["손님 기억", "바깥", "가게마다의 사실과 의견"], ["이웃 대화", "바깥", "방문마다 이웃과 나누는 말"],
            ["게시판 후기", "바깥", "손님 글, 좋아요"], ["시장 원장", "바깥", "정산 기록(단일 진실)"]]},
 {"id": "owner", "title": "사람 승인", "who": "사장님 (미니앱)", "kpi": None,
  "boxes": [["미니앱", "사람", "[승인 요청]에 승인·거절, 의견·지시"], ["policy.json", "사람", "가격·한도·할인: 사장님만 바꾼다"]]},
]
# from, to, file (None = not a file), max age in minutes (None = event-driven), state when not measured
LINKS = [
 ["marketing_prices.py", "shopagent + 작은 도구 20개", "data/prices.json", 45, None],
 ["marketing_prices.py", "buy_plan (marketing_prices.py)", "data/products.json", 45, None],
 ["marketing_prices.py", "consult.py", "data/sellers.json", 45, None],
 ["review_team.py", "shopagent + 작은 도구 20개", "data/customers.json", 45, None],
 ["review_team.py", "shopagent + 작은 도구 20개", "data/care_hq.json", 45, None],
 ["review_team.py", "buy_plan (marketing_prices.py)", "data/needs.json", 45, None],
 ["review_team.py", "consult.py", "data/needs.json", 45, None],
 ["review_team.py", "consult.py", "hq/review_summary.json", 45, None],
 ["review_team.py", "forumpost (지점장)", "data/leads.json", 45, None],
 ["live (응대 도구)", "metrics.py", "data/visits.jsonl", None, None],
 ["live (응대 도구)", "review_team.py", "data/asks.jsonl", None, None],
 ["metrics.py", "consult.py", "hq/metrics.jsonl", 45, None],
 ["metrics.py", "미니앱", "app/metrics.json", 45, None],
 ["consult.py", "apply.py", "hq/consults.jsonl", 200, None],
 ["apply.py", "buy_plan (marketing_prices.py)", "hq/levers.json", None, None],
 ["apply.py", "consult.py", "hq/changes.jsonl", None, None],
 ["apply.py", "미니앱", "app/loop.json", 45, None],
 ["consult.py", "supply (지점장 도구)", "logs/forge.jsonl", None, None],
 ["buy_plan (marketing_prices.py)", "supply (지점장 도구)", "data/buy_plan.json", 45, None],
 ["supply_bell.py", "지점장", "hq/bell_state.json", 60, None],
 ["supply (지점장 도구)", "shopagent + 작은 도구 20개", "data/book.jsonl", None, None],
 ["shopagent + 작은 도구 20개", "미니앱", "app/live.json", None, None],
 ["시장 원장", "shopagent + 작은 도구 20개", "data/settle_state.json", None, None],
 ["policy.json", "shopagent + 작은 도구 20개", "policy.json", None, None],
 ["shopagent + 작은 도구 20개", "손님 기억", None, None, "outside"],
 ["손님 기억", "이웃 대화", None, None, "outside"],
 ["forumpost (지점장)", "게시판 후기", None, None, "outside"],
 ["게시판 후기", "review_team.py", "hq/forum_state.json", 45, None],
 ["지점장", "미니앱", "logs/app.jsonl", None, None],
 ["metrics.py", "hq/managers.json (승진·강등)", None, None, "planned"],
 ["시장 원장", "metrics.py", "hq/cash_state.json", 45, None],
 ["게시판 후기", "metrics.py", "hq/metrics.jsonl", 45, None],
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    a = ap.parse_args()
    root, now = Path(a.dir), time.time()

    def js(p, d):
        try: return json.loads((root / p).read_text(encoding="utf-8"))
        except (OSError, ValueError): return d
    links = []
    for src, dst, f, max_age, state in LINKS:
        age = None
        if f:
            try: age = int((now - os.path.getmtime(root / f)) / 60)
            except OSError: age = None
        if state is None:
            state = "missing" if f and age is None else "stale" if max_age and age is not None and age > max_age else "live"
        links.append({"from": src, "to": dst, "file": f, "age_min": age, "max_age_min": max_age, "state": state})
    needs = js("data/needs.json", {})
    last = {}
    try: last = json.loads((root / "hq" / "metrics.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    except (OSError, ValueError, IndexError): pass
    h6 = last.get("h6") or {}
    verdicts = [v.get("verdict") for line in (root / "hq" / "consults.jsonl").read_text(encoding="utf-8").splitlines()[-12:]
                for v in (json.loads(line).get("answer") or {}).get("verdicts") or []] if (root / "hq" / "consults.jsonl").exists() else []
    plan = js("data/buy_plan.json", {})
    kpi = {
        "needs": f"니즈 기록 {sum(r[1] + r[2] for r in needs.get('forum', []))}건(게시판) · {sum(r[1] for r in needs.get('asked_us', []))}건(우리 가게)",
        "verdicts": "실행기 판정: " + " · ".join(f"{k} {v}" for k, v in (js("app/loop.json", {}).get("verdicts") or {}).items()) + f" · 사장님 대기 {len(js('app/loop.json', {}).get('hq_todo') or [])}건",
        "plan": f"매입 계획 {len(plan.get('items', []))}품목 (시험 {sum(1 for i in plan.get('items', []) if str(i.get('why', '')).startswith('trial'))})",
        "answers": f"6시간 문의 {h6.get('visits', 0)} · 견적 {h6.get('quoted', 0)} · 판매 {h6.get('sales', 0)} · 응답 없음 {h6.get('no_answer', 0)} · 결제 거절 {h6.get('checkout_refused', 0)}",
        "repeat": f"게시판 최근 100개 중 우리 언급 {h6.get('forum_mentions')}건(상위 3곳 평균의 {h6.get('forum_mention_share')}배) · 순위 {h6.get('rank')} · 구매 손님 {last.get('customers_total', 0)}명 중 다시 산 손님 {last.get('repeat_customers', 0)}명",
    }
    zones = [{"id": z["id"], "title": z["title"], "who": z["who"], "kpi": kpi.get(z["kpi"]) if z["kpi"] else None,
              "boxes": [{"name": b[0], "runs": b[1], "does": b[2]} for b in z["boxes"]]} for z in ZONES]
    count = lambda s: sum(1 for l in links if l["state"] == s)
    out = {"at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "loop": ["sense", "diagnose", "stock", "serve", "reputation", "sense"],
           "zones": zones, "links": links, "counts": {"live": count("live"), "stale": count("stale"), "missing": count("missing"),
                                                      "planned": count("planned"), "outside": count("outside")}}
    (root / "app" / "org.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"[org] {out['at']} links: {out['counts']}")


if __name__ == "__main__":
    main()
