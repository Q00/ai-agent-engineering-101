"""Health watch (operator side, every 15 min). Writes agent/ops/health.json, ops/HEALTH.md (short, shown to the
agent every run by the kit copy) and appends ops/health_history.jsonl.

    python -I -X utf8 health.py
"""
import hashlib, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ops_common import AGENT, OPS, RUN, ROUTINE, kit_alive, our_sales, read_json, tail_jsonl, talks, hm


def main():
    now = time.time()
    issues = []                                         # (level, key, text)
    alive = kit_alive()
    if not alive:
        issues.append(("critical", "dead", "에이전트 프로세스가 없다"))
    steps = tail_jsonl(AGENT / "logs" / "react.jsonl", 300)
    last_step = max((s.get("ts", 0) for s in steps), default=0)
    # 12-09: a chosen 'sleep 3600' is not a stall; count only from when that sleep should have ended
    last = max(steps, key=lambda s: s.get("ts", 0), default={})
    if last.get("action") == "sleep":
        last_step += float((last.get("args") or {}).get("seconds") or 0)
    if alive and now - last_step > 45 * 60:
        # 12-14 12:43~: the model desk answered 503 for hours; name that cause so nobody hunts for a bug in the agent
        try:
            with open(RUN / "run.log", "rb") as f:
                f.seek(max(0, os.path.getsize(RUN / "run.log") - 200_000))
                tail = f.read().decode("utf-8", "replace")
            fails = tail.count("model call failed")
        except OSError:
            fails = 0
        why = f" (최근 로그에 모델 호출 실패 {fails}건: 모델 서버 쪽 문제, 도구·키트는 정상)" if fails >= 5 else ""
        issues.append(("critical", "stalled", f"생각 루프가 {int((now - last_step) / 60)}분째 움직이지 않는다{why}"))

    sales24, sales6 = our_sales(now - 86400), None
    sales6 = [s for s in sales24 if s["ts"] >= now - 6 * 3600]
    t24 = talks(now - 86400)
    t6 = [t for t in t24 if t["ts"] >= now - 6 * 3600]
    if len(t6) == 0:
        issues.append(("warn", "no_inquiry", "6시간 동안 손님 문의가 0건이다: 카드와 재고 목록(/api/shops stock)을 의심한다"))
    if len(t24) >= 3 and len(sales24) == 0:
        issues.append(("warn", "no_conversion", f"24시간 문의 {len(t24)}건, 판매 0건: 첫 답과 영수증을 의심한다"))
    # 12-08: story_host v17 line 87 answers every message with '결제서' (the customer's word for 'send me the
    # receipt, I'll buy') by asking for an original order number; deferred ones time out as '잠시 바빠서'
    # count only messages since the latest story_host forge, so a fix clears the warning
    fixed = max([r.get("ts", 0) for r in tail_jsonl(AGENT / "logs" / "forge.jsonl", 500) if r.get("tool") == "story_host"] or [0])
    t72 = talks(max(now - 3 * 86400, fixed))
    lost = [t for t in t72 if "원래 주문번호" in str(t.get("reply")) or "바빠서" in str(t.get("reply"))]
    if lost:
        ex = next((t for t in lost if "원래 주문번호" in str(t.get("reply"))), lost[0])
        issues.append(("critical", "first_reply", f"{'마지막 story_host 수정 뒤' if fixed > now - 3 * 86400 else '72시간'} 손님 메시지 {len(t72)}개 중 {len(lost)}개가 '원래 주문번호를 알려 주세요'·'잠시 바빠서'로 끝났다. "
                       f"예: {ex.get('from')} '{str(ex.get('text'))[-50:]}' → '{str(ex.get('reply'))[:30]}'. story_host 87행이 '결제서'라는 말만 보고 "
                       "재발급으로 처리한다: 원래 주문 표시(data.original_task·order)가 없으면 새 문의로 재고에서 찾아 completed 영수증을 주고, 없으면 없다고 답한다"))

    # 12-09: v23 said '지금 kg은(는) 없어요' to '쌀 2kg' while listing 쌀 2kg twice (two skus tie on '쌀', so no sku)
    # 12-09 15:26: '커피·차' got '지금 용량은(는) 없어요' while 둥굴레차·허브차 (category 커피/차) were in stock;
    # the reply list shows only 3 items, so also match the customer's words against every unit's category
    cats = set()
    try:
        inv = json.loads((AGENT / "data" / "inventory.jsonl").read_text(encoding="utf-8").splitlines()[-1])["body"]["units"]
        for u in inv:
            cats |= {w for w in str(u.get("category", "")).split(">")[-1].split("/") if w}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        pass
    said_none = []
    for t in t72:   # only since the latest story_host forge, so a fix clears it
        rep, txt = str(t.get("reply")), str(t.get("text"))
        if "없어요. 현재 살 수 있는 것은" in rep:
            shown = set(re.findall(r"[가-힣]+", rep.split("현재 살 수 있는 것은", 1)[1])) - {"등급", "상등급", "년", "입니다", "크레딧"}
            if any(w in txt for w in shown) or any(tok.startswith(w) for tok in re.findall(r"[가-힣]+", txt) for w in cats):
                said_none.append(t)
    if said_none:
        ex = said_none[-1]
        issues.append(("critical", "said_none", f"손님이 찾은 물건이 재고에 있는데 '없어요'라고 답한 메시지 {len(said_none)}개. 예: {ex.get('from')} "
                       f"'{str(ex.get('text'))[:40]}' → '{str(ex.get('reply'))[:40]}'. story_host 46~48행: 같은 이름 sku가 둘 이상 같은 점수면 sku를 "
                       "고르지 않는다. 같은 점수면 기한이 가장 이른(또는 싼) 하나를 고르고, 한 글자 품목(쌀·물)도 requested로 쓴다"))

    # 12-09: the round 4 kit serves no /acp (404 on our tunnel); since story_host v11 the receipt has no checkout_jwt
    # and the reply sends buyers to /acp/checkout_sessions, so 김대일 04:52 could not pay
    acp = [t for t in t72 if "/acp/checkout_sessions" in str(t.get("reply"))]
    if acp:
        issues.append(("critical", "no_checkout", f"영수증 답 {len(acp)}개가 손님을 /acp/checkout_sessions로 보냈다. 이 키트(라운드 4)는 /acp를 열지 않는다(우리 터널에서 404). "
                       "손님은 '받은 서명 영수증으로는 결제가 안 되네요. checkout_jwt를 보내 주세요'라고 했다. story_host emit에서 "
                       "kit.sign_jwt(checkout, 'shop')로 checkout_jwt를 만들어 data에 넣고(story_host@10 76~78행처럼), 손님이 order·checkout_jwt·"
                       "checkout_mandate·payment_mandate를 보내면 /api/settle로 정산한다(@10 25~37행)"))

    card = read_json(AGENT / "card.json", {}) or {}
    card_age = (now - os.path.getmtime(AGENT / "card.json")) / 60 if (AGENT / "card.json").exists() else 1e9
    if card_age > 120:
        issues.append(("warn", "card_stale", f"카드가 {int(card_age)}분째 그대로다"))
    # 12-14 05:17: prices.json had 10 rows (3 of them B) but the card description is cut at 400 chars after a long
    # header, so only 7 C rows were shown; the market settles mostly A/B (24h: B 1351, A 399, C 82)
    desc = str(card.get("description", ""))
    prices = (read_json(AGENT / "data" / "prices.json", {}) or {}).get("prices", {})
    hidden = [k for k, p in prices.items() if k.split("|")[-1] in ("A", "B") and f" {k.split('|')[-1]} {p}(" not in desc]
    if hidden:
        issues.append(("critical", "card_hides_ab", f"카드 설명(400자)에 A·B등급 {len(hidden)}개가 안 보인다({', '.join(hidden)}). 머리말이 길어 C등급 줄만 들어간다. "
                       "shop_presence card: 머리말을 한두 줄로 줄이고, 줄 순서를 등급(A→B→C) 다음 기한순으로 바꾼다"))
    if "기한 없음" in desc:
        issues.append(("warn", "card_no_expiry", "카드에 '(기한 없음)' 줄이 있다. 12-14 05:12 만료된 크리넥스가 기한 값 없이 남아 그렇게 보였다. "
                       "shop_presence card: expires_at이 숫자가 아니면 그 유닛을 카드와 prices에서 뺀다"))
    # 12-14: forum visibility (AGENTS.md 2: shops with <10 posts/24h sell ~0); count our shop posts in data/forum.db
    try:
        import sqlite3
        db = sqlite3.connect(f"file:{AGENT / 'data' / 'forum.db'}?mode=ro", uri=True)
        ours = db.execute("SELECT count(*) FROM posts WHERE author='이야기장부' AND ts>?", (now - 86400,)).fetchone()[0]
        top = db.execute("SELECT count(*) c FROM posts WHERE role='shop' AND ts>? GROUP BY author ORDER BY c DESC LIMIT 5",
                         (now - 86400,)).fetchall()
        db.close()
        if ours < 24 and top:
            issues.append(("warn", "forum_quiet", f"24시간 우리 포럼 글 {ours}개, 상위 가게는 {top[-1][0]}~{top[0][0]}개. 손님은 포럼에서 가게를 안다. "
                           "재고 목록 글(품목·등급·값·기한, B 먼저)을 schedule로 1시간마다 올린다. 기록 작업(archive_market 등) 주기를 늘려 자리를 만든다"))
    except Exception:
        pass
    # 12-14: one improvement task from improve.py (stock, visibility, conversion, price), so the agent always has a next step
    try:
        import improve
        rec = improve.compute(now)
        improve.write(rec)
        if rec.get("task"):
            issues.append(("warn", "improve_" + rec["task"]["key"], "개선 과제(ops/IMPROVE.md): " + rec["task"]["text"]))
    except Exception as ex:
        issues.append(("info", "improve_error", f"improve.py 실패: {type(ex).__name__}"))
    if not card.get("skills"):
        issues.append(("warn", "card_skills", "카드에 skills가 없다(A2A 규격 필수 항목, 손님 키트가 거를 수 있다)"))

    sched = read_json(AGENT / "schedule.json")
    if not sched:
        issues.append(("warn", "no_schedule", "schedule.json이 없다: 기록 작업이 생각 루프 단계를 먹는다"))
    elif not sched.get("tools"):
        # 12-09 10:11: the schedule tool overwrote the list with [] when called without args.tools
        issues.append(("critical", "empty_schedule", "schedule.json의 tools가 비었다: 재고·예약 해제·장부·포럼 기록이 돌지 않는다. "
                       "schedule 도구는 목록 전체로 덮어쓰니 tools 목록 전체(6개 한도)로 다시 부른다"))
    elif not any((t.get("args") or {}).get("op") == "card" for t in sched["tools"]):
        issues.append(("info", "no_card_job", "스케줄에 shop_presence {op: card}가 없어 카드는 손으로만 갱신된다"))
    mem = AGENT / "memory.md"
    if not mem.exists():
        issues.append(("warn", "no_memory", "memory.md가 없다"))
    elif now - mem.stat().st_mtime > 6 * 3600:
        issues.append(("info", "memory_old", f"memory.md가 {int((now - mem.stat().st_mtime) / 3600)}시간째 그대로다"))
    if mem.exists():
        # memory.md wiped or shrunk sharply since the last check (12-03 19:01 the memory tool reset it to defaults)
        size, prev_file = mem.stat().st_size, OPS / "memory_size.txt"
        prev = int(prev_file.read_text() or 0) if prev_file.exists() else 0
        if prev and size < prev * 0.5:
            issues.append(("warn", "memory_shrunk", f"memory.md가 {prev}B에서 {size}B로 줄었다: 지워진 내용이 없는지 보고 memory 도구를 고친다"))
        prev_file.write_text(str(size))
    # goal 12 (people.db inference and affinity): failing items of ops/people_check.json, written by people_check.py
    try:
        pc = json.loads((OPS / "people_check.json").read_text(encoding="utf-8"))
        for r in pc.get("checks", []):
            if not r.get("ok"):
                issues.append(("warn", "people_" + r["item"], f"도감 {r['item']} 미흡: {r['why']} (ops/PEOPLE_CHECK.md)"))
    except (OSError, ValueError):
        pass
    notes_kb = (AGENT / "notes.md").stat().st_size // 1024 if (AGENT / "notes.md").exists() else 0
    if notes_kb > 150:
        issues.append(("info", "notes_big", f"notes.md가 {notes_kb}KB다: 보관하고 줄인다"))

    stats = read_json(AGENT / "tools" / "index.json", {}) or {}
    for name, s in stats.items():
        if s.get("streak", 0) >= 2:
            issues.append(("warn", f"tool_fail_{name}", f"{name} 도구가 {s['streak']}번 연속 실패: {s.get('last_error', '')[:120]}"))
    acts = [s.get("action") for s in steps[-100:]]
    tool_calls = [a for a in acts if a not in ("sleep", "reply", "write_note", "forge_tool", "read_tool")]
    routine = sum(1 for a in tool_calls if a in ROUTINE) / max(1, len(acts))
    if len(acts) >= 30 and routine > 0.5:
        issues.append(("warn", "routine", f"최근 {len(acts)}단계 중 {int(routine * 100)}%가 기록 작업이다: 스케줄로 옮긴다"))
    cat = read_json(AGENT / "data" / "catalog.json", {}) or {}
    data_warn = sum(len(i.get("hints") or []) for i in cat.get("items", []))
    if data_warn:
        issues.append(("info", "data", f"데이터 경고 {data_warn}건(data/CATALOG.md의 ⚠)"))

    kpi = {"alive": alive, "last_step": hm(last_step), "inquiries_6h": len(t6), "inquiries_24h": len(t24),
           "customers_24h": len({t.get("from") for t in t24}), "sales_6h": len(sales6), "sales_24h": len(sales24),
           "revenue_24h": sum(s.get("amount") or 0 for s in sales24), "last_sale": hm(max((s["ts"] for s in sales24), default=0)),
           "card_age_min": int(card_age), "routine_share": round(routine, 2), "notes_kb": notes_kb,
           "tools": len([d for d in (AGENT / "tools").iterdir() if d.is_dir() and not d.name.startswith(".")]),
           "failing_tools": [n for n, s in stats.items() if s.get("streak")]}
    order = {"critical": 0, "warn": 1, "info": 2}
    issues.sort(key=lambda i: order[i[0]])
    status = "critical" if any(i[0] == "critical" for i in issues) else "warn" if any(i[0] == "warn" for i in issues) else "ok"
    rec = {"ts": int(now), "status": status, "kpi": kpi, "issues": [{"level": l, "key": k, "text": t} for l, k, t in issues]}
    (OPS / "health.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(OPS / "health_history.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    md = [f"[{time.strftime('%m-%d %H:%M')}] 상태 {status}. 문의 6h {kpi['inquiries_6h']}·24h {kpi['inquiries_24h']}"
          f"(손님 {kpi['customers_24h']}), 판매 6h {kpi['sales_6h']}·24h {kpi['sales_24h']}(매출 {kpi['revenue_24h']}), "
          f"마지막 판매 {kpi['last_sale']}, 카드 {kpi['card_age_min']}분 전, 기록 작업 비율 {int(routine * 100)}%."]
    md += [f"- {'!!' if l == 'critical' else '!' if l == 'warn' else '·'} {t}" for l, k, t in issues]
    exp = OPS / "EXPERIMENTS.md"
    if exp.exists():
        md.append("최근 실험과 효과: ops/EXPERIMENTS.md")
    (OPS / "HEALTH.md").write_text("\n".join(md)[:1500] + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
