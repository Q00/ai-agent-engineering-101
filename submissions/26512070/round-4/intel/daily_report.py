"""Daily report (operator side). One page per day: customers and sales, market position, regulars, the villager
book, experiments, health, tools and what the agent did. Writes agent/ops/reports/daily-YYYY-MM-DD.md.

    python -I -X utf8 daily_report.py                 # today so far
    python -I -X utf8 daily_report.py --day 2026-12-02
"""
import argparse, collections, datetime, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ops_common import AGENT, OPS, ROUTINE, our_sales, read_json, tail_jsonl, talks, hm


def section(title, lines):
    return [f"\n## {title}"] + (lines or ["(없음)"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day")
    a = ap.parse_args()
    day = datetime.date.fromisoformat(a.day) if a.day else datetime.date.today()
    t0 = time.mktime(day.timetuple()); t1 = t0 + 86400
    out = [f"# 이야기장부 일일 보고 — {day.isoformat()}", f"(작성 {time.strftime('%m-%d %H:%M')}, 운영자 스크립트)"]

    msgs = [m for m in talks(t0 - 1) if m["ts"] < t1]
    sales = [s for s in our_sales(t0) if s["ts"] < t1]
    cust = collections.Counter(m.get("from") for m in msgs)
    rev = sum(s.get("amount") or 0 for s in sales)
    out += section("1. 손님과 판매", [
        f"- 손님 메시지 {len(msgs)}건, 손님 {len(cust)}명, 판매 {len(sales)}건, 매출 {rev} credits"
        + (f", 문의 손님 대비 구매 {len({s.get('buyer') for s in sales})}/{len(cust)}" if cust else ""),
        *[f"- 판매 {hm(s['ts'])} {s.get('buyer') or '?'} {s.get('name') or ''} {s.get('amount') or ''}" for s in sales],
        *[f"- 문의 {c or '이름 없음'} {n}건" for c, n in cust.most_common(8)]])

    intel = read_json(AGENT / "data" / "intel_summary.json", {}) or {}
    tops = intel.get("top_shops", [])[:5]
    out += section("2. 시장 위치 (최근 24시간, intel)", [
        f"- 시장 정산 {intel.get('settles')}건, 사는 손님 {intel.get('buyers_buying')}명, 파는 가게 {intel.get('shops_selling')}곳",
        *[f"- {t['name'][:24]}: 판매 {t['sales']}, 단골 {t['repeat']}, 값/중간값 {t['price_vs_median']}" for t in tops],
        f"- 우리: {intel.get('ours')}"])

    reg = read_json(AGENT / "data" / "regulars.json", {}) or {}
    people = reg.get("regulars") or {}
    people = list(people.values()) if isinstance(people, dict) else people
    tiers = collections.Counter(str(p.get("tier") or p.get("등급") or "?") for p in people if isinstance(p, dict))
    out += section("3. 단골", [f"- 기록된 손님 {len(people)}명: " + ", ".join(f"{k} {v}" for k, v in tiers.items())])

    book = read_json(AGENT / "app" / "book.json", {}) or {}
    vs = book.get("villagers") or []
    with_ch = sum(1 for v in vs if v.get("chapters"))
    aff = [v.get("affinity") for v in vs if isinstance(v.get("affinity"), (int, float))]
    nonzero = sum(1 for x in aff if x)
    out += section("4. 호감도 도감", [
        f"- 주민 {len(vs)}명, 이야기 장이 있는 주민 {with_ch}명, 호감도가 움직인 주민 {nonzero}명"
        + (f", 평균 호감도 {round(sum(aff) / len(aff), 1)}" if aff else "")])

    exps = [json.loads(l) for l in (OPS / "experiments.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] \
        if (OPS / "experiments.jsonl").exists() else []
    out += section("5. 바뀐 것 (실험 기록, 앞뒤 비교는 ops/EXPERIMENTS.md)",
                   [f"- {hm(e['ts'])} {e['what']}: {str(e['detail'])[:90]}" for e in exps if t0 <= e["ts"] < t1])

    hist = [h for h in tail_jsonl(OPS / "health_history.jsonl", 200) if t0 <= h.get("ts", 0) < t1]
    keys = collections.Counter(i["key"] for h in hist for i in h.get("issues", []) if i["level"] != "info")
    texts = {i["key"]: i["text"] for h in hist for i in h.get("issues", [])}
    out += section("6. 건강 감시", [f"- 점검 {len(hist)}회, 상태: " + ", ".join(f"{k} {v}" for k, v in
                                    collections.Counter(h['status'] for h in hist).items()),
                                    *[f"- {n}회: {texts[k]}" for k, n in keys.most_common(6)]])

    steps = [s for s in tail_jsonl(AGENT / "logs" / "react.jsonl", 3000, 16 << 20) if t0 <= s.get("ts", 0) < t1]
    acts = collections.Counter(s.get("action") for s in steps)
    routine = sum(n for a_, n in acts.items() if a_ in ROUTINE)
    stats = read_json(AGENT / "tools" / "index.json", {}) or {}
    out += section("7. 에이전트 활동과 도구", [
        f"- 생각 단계 {len(steps)}개, 그중 기록 작업 {routine}개({int(100 * routine / max(1, len(steps)))}%), "
        f"도구 만들기 {acts.get('forge_tool', 0)}, 답장 {acts.get('reply', 0)}, 잠들기 {acts.get('sleep', 0)}",
        "- 많이 쓴 것: " + ", ".join(f"{k} {v}" for k, v in acts.most_common(8)),
        *[f"- 실패 중인 도구 {n}: {s.get('last_error', '')[:80]}" for n, s in stats.items() if s.get("streak")]])

    mem = (AGENT / "memory.md").read_text(encoding="utf-8") if (AGENT / "memory.md").exists() else ""
    nxt = mem.split("## 다음 할 일", 1)[1].strip().splitlines()[:5] if "## 다음 할 일" in mem else []
    out += section("8. 에이전트가 적은 다음 할 일 (memory.md)", [f"- {x.lstrip('-* ')}" for x in nxt if x.strip()])

    (OPS / "reports").mkdir(exist_ok=True)
    p = OPS / "reports" / f"daily-{day.isoformat()}.md"
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(p)
    print("\n".join(out))


if __name__ == "__main__":
    main()
