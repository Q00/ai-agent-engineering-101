#!/usr/bin/env python3
"""Strategist: an LLM that revises the shop's strategy as small experiments, inside code guardrails, with the owner's
one-click approval. (The person 12-14 18:4x: "LLM이 전략을 수정하고 이런게 잘 돌면 좋겠는데", then "승인 버튼까지".)

    python harness/strategist.py           # one turn: judge running experiments, then propose (system crontab, :20 and :50)
    python harness/strategist.py --dry     # print the KPI table and the LLM's raw answer, write nothing

One turn:
  1. KPI table by code: per product stock by grade, prices, recent buy costs (the price floor), sales and margin
     3 h / 24 h, market price quartiles, buy declines; rice price ladder; our market share; the close and wind-down stage.
  2. Experiment ledger: harness/strategist_history.json (past experiments and lessons) + our own judged experiments.
  3. Haiku (claude -p, subscription) proposes at most 2 experiments as JSON, or none.
  4. Code validates each: allowed fields only (a price of a stocked product, a target decrease, rice buy grades),
     price >= highest recent buy cost + 600 and within 15 % of today's price, no target increase during the wind-down,
     the experiment ends before 22:00 (stage D; 21:00 until the person moved it at 20:3x on 12-14), one experiment per product. Rejections are kept with the reason.
  5. Each valid proposal carries a ready owner message (write_plan, the same format as every other owner message);
     the 운영실 tab shows it with an approve button that sends it through the app's chat.
  6. Applied experiments are found in the agent's own write_plan; after their hours they are judged by code (margin per
     hour of that product against the hours before and the same hours yesterday) and a revert message is prepared
     when they fail. Every event goes to harness/out/strategist/ledger.jsonl.
"""
import collections, json, math, os, re, subprocess, sys, tempfile, time

R4 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(R4, "harness", "out", "strategist")
os.makedirs(OUT, exist_ok=True)
STATE, LEDGER = os.path.join(OUT, "state.json"), os.path.join(OUT, "ledger.jsonl")
MSGS = os.path.expanduser("~/Desktop/han/agent-market/owner-msgs")
DRY = "--dry" in sys.argv
T = lambda s: time.mktime(time.strptime(s, "%Y-%m-%d %H:%M"))
CLOSE, STAGE_D, LAST_PROPOSAL, WIND = T("2026-12-15 00:00"), T("2026-12-14 22:00"), T("2026-12-14 21:00"), T("2026-12-14 12:00")
STAGES = [("12:00", "A", "쌀 8 · 계란 3 · 나머지 1"), ("17:02", "B", "쌀 6 · 계란 2"), ("19:02", "C", "쌀 4 · 계란 1 · 김치·크리넥스·칼국수 0"),
          ("22:02", "D", "모든 매입 중단"), ("22:20", "가격", "남은 재고 약 10% 인하")]
HAIKU = ["claude", "-p", "--model", "haiku", "--effort", "low", "--max-budget-usd", "0.05", "--tools", "",
         "--setting-sources", "", "--safe-mode", "--strict-mcp-config", "--disable-slash-commands",
         "--permission-prompts", "none", "--prompt-suggestions", "false", "--no-session-persistence"]
SYSTEM = (
    "너는 마을 장터 가게 '마을곳간'의 전략 담당이다. 사장에게 작은 실험을 제안한다. 반드시 JSON 하나만 출력한다.\n"
    "형식: {\"proposals\": [{\"title\": 짧은 제목, \"sku\": SKU, \"field\": \"price.A\"|\"price.B\"|\"price.C\"|\"target\"|\"buy\", "
    "\"to\": 새 값(가격·목표는 정수, buy는 등급 목록), \"hypothesis\": 왜 이익이 늘어나는지 한두 문장, \"metric\": \"그 품목의 시간당 남긴 돈\", "
    "\"hours\": 1~2, \"success\": 성공 기준 한 문장, \"revert\": 되돌릴 조건 한 문장}], \"no_change_reason\": 제안이 없을 때 이유}\n"
    "규칙: 제안은 0~2개. 근거가 약하면 제안하지 말고 no_change_reason을 쓴다. 표에 있는 숫자만 근거로 쓴다. "
    "지난 실험에서 실패한 방향(예: 쌀 B 인상, 할인, 요청 2건으로 품목 추가)은 다시 제안하지 않는다. "
    "가격은 표의 '하한' 아래로 내리지 않고 오늘 가격의 ±15% 안에서만 바꾼다. 재고 정리 중이므로 목표(target)는 줄이기만 한다. "
    "buy는 쌀(새청무)에만 쓰고 B를 항상 포함한다. 실험은 22:00 전에 끝나야 한다. 새 품목은 추가하지 않는다. "
    "지금 값과 같은 값으로 바꾸는 제안은 하지 않는다.\n"
    "쓸 수 있는 수단과 효과: (1) 가격 - 재고가 남아 안 팔리는 등급은 내리면 마감 전에 팔 수 있고, 시장 중간값보다 많이 비싼 품목은 손님이 다른 가게로 간다. "
    "(2) target 줄이기 - 24시간 판매가 거의 없는 품목은 0으로 해서 돈이 재고로 묶이지 않게 한다. "
    "(3) 쌀 buy에 A나 C 추가 - 쌀 B 재고가 목표보다 적고 B 견적이 드물 때만 의미가 있다. "
    "마감(24:00) 때 남은 재고는 돈이 되지 않으므로, 지금은 '남을 재고를 줄이면서 이익을 지키는' 실험이 좋다.")


def jl(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for l in f:
                try:
                    yield json.loads(l)
                except ValueError:
                    pass
    except FileNotFoundError:
        return


def read(path, default=None):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def log(ev):
    ev["ts"] = int(time.time())
    if not DRY:
        with open(LEDGER, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def facts(now, plan):
    """Everything the table and the validator need, from the shop's own records."""
    feed = read(os.path.join(R4, "app", "feed.json"), {}) or {}
    ops, ins = feed.get("ops") or {}, feed.get("insights") or {}
    sales = [s for s in jl(os.path.join(R4, "logs", "sales.jsonl")) if (s.get("ts") or 0) + 395 >= now - 48 * 3600]
    costs, declines = collections.defaultdict(int), collections.defaultdict(collections.Counter)
    for e in jl(os.path.join(R4, "logs", "react.jsonl")):
        if e.get("action") != "window_buyer" or e.get("ts", 0) < now - 72 * 3600:
            continue
        try:
            r = json.loads(e.get("observation") or "")["result"]
        except (ValueError, KeyError, TypeError):
            continue
        for b in r.get("bought", []):
            costs[(b.get("sku"), b.get("grade"))] = max(costs[(b.get("sku"), b.get("grade"))], int(b.get("cost") or 0))
        if e["ts"] >= now - 24 * 3600:
            for d in r.get("declined", []):
                declines[d.get("sku")][d.get("why")] += 1
    shelf = {s.get("short"): s for s in ops.get("shelf") or []}
    pp = {p["sku"]: p for p in ins.get("price_position") or []}
    rows = []
    for k, p in plan.items():
        if not isinstance(p, dict):
            continue
        sh = shelf.get(p.get("short")) or {}
        stock = sh.get("A", 0) + sh.get("B", 0) + sh.get("C", 0)
        if not (p.get("target") or stock):
            continue
        s3 = [s for s in sales if s.get("sku") == k and s["ts"] + 395 >= now - 3 * 3600]
        s24 = [s for s in sales if s.get("sku") == k and s["ts"] + 395 >= now - 24 * 3600]
        floor = {g: int(math.ceil((costs.get((k, g), 0) + 600) / 100) * 100) for g in "ABC" if costs.get((k, g))}
        rows.append({"sku": k, "short": p.get("short"), "target": p.get("target") or 0, "price": p.get("price") or {},
                     "buy": p.get("buy"), "stock": {g: sh.get(g, 0) for g in "ABC"}, "floor": floor,
                     "sold3": len(s3), "sold24": len(s24), "margin24": round(sum(s.get("cash_left") or 0 for s in s24)),
                     "market": {q: (pp.get(k) or {}).get(q) for q in ("p25", "med", "p75")},
                     "declines": dict(declines.get(k, {}))})
    mh = (ins.get("market_hourly") or [])[-6:]
    share = (sum(h["ours"] for h in mh), sum(h["market"] for h in mh))
    return {"rows": rows, "ladder": ops.get("rice_ladder") or [], "share6h": share}


def table(now, f, judged):
    stage = [s for s in STAGES if time.strftime("%H:%M", time.localtime(now)) >= s[0]]
    nxt = [s for s in STAGES if time.strftime("%H:%M", time.localtime(now)) < s[0]]
    out = [f"지금 {time.strftime('%m-%d %H:%M', time.localtime(now))}, 마감 24:00까지 {(CLOSE - now) / 3600:.1f}시간. "
           f"재고 정리: 지금 {stage[-1][1] + '단계 (' + stage[-1][2] + ')' if stage else '시작 전'}; "
           f"다음 {nxt[0][0] + ' ' + nxt[0][1] + ' (' + nxt[0][2] + ')' if nxt else '없음'}.",
           f"최근 6시간 시장 판매 {f['share6h'][1]}건 중 우리 {f['share6h'][0]}건.", "",
           "읽는 법: '지금 매입 등급' = 공급창에서 사는 등급. 매입 거절 중 '매입 등급 아님'은 계획에 없는 등급(대개 A·C) 견적을 일부러 안 산 것이고, "
           "'최대 원가 초과'는 상한보다 비싼 견적, '남은 시간 부족'은 유통기한이 짧은 견적이다. 재고가 목표 이상이면 더 사지 않는다. "
           "손님에게는 가장 좋은 등급부터 내놓는다(B가 있으면 C는 안 보인다).",
           "품목 | 목표 | 재고 A/B/C | 지금 매입 등급 | 가격 A/B/C | 하한(최근 매입원가+600) A/B/C | 우리 B가격/시장 중간값 | 3시간 판매 | 24시간 판매 | 24시간 남긴 돈 | 매입 거절(24시간)"]
    for r in f["rows"]:
        pr, fl, st, mk = r["price"], r["floor"], r["stock"], r["market"]
        rel = f"{pr.get('B')}/{mk['med']} ({(pr.get('B') / mk['med'] - 1) * 100:+.0f}%)" if pr.get("B") and mk.get("med") else "-"
        out.append(f"{r['short']} ({r['sku']}) | {r['target']} | {st['A']}/{st['B']}/{st['C']} | {'·'.join(r['buy'] or []) or '-'} | "
                   f"{pr.get('A', '-')}/{pr.get('B', '-')}/{pr.get('C', '-')} | {fl.get('A', '-')}/{fl.get('B', '-')}/{fl.get('C', '-')} | {rel} | "
                   f"{r['sold3']} | {r['sold24']} | {r['margin24']:,} | "
                   + (", ".join(f"{k} {v}" for k, v in r["declines"].items()) or "-"))
    out += ["", "쌀 가격 사다리(최근 6시간, 가게: 판매 수 · 가격): " + "; ".join(
        f"{x['shop']}: {x['n']}개 · {', '.join(str(p) for p in x['prices'])}" for x in f["ladder"])]
    hist = (read(os.path.join(R4, "harness", "strategist_history.json"), {}) or {}).get("experiments", [])
    out += ["", "지난 실험과 교훈:"] + [f"- {h['when']}: {h['change']} -> {h['result']} ({h['verdict']}). 교훈: {h['lesson']}" for h in hist]
    out += [f"- {j['title']}: {j['verdict']} ({j['note']})" for j in judged]
    return "\n".join(out)


def ask(text):
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDECODE") and k != "CLAUDE_CODE_ENTRYPOINT"}
    env.setdefault("CLAUDE_CONFIG_DIR", os.path.expanduser("~/.claude-jiseok"))
    env["PATH"] = os.path.expanduser("~/.local/bin") + ":/usr/local/bin:/usr/bin:/bin:" + env.get("PATH", "")
    try:
        r = subprocess.run(HAIKU + ["--system-prompt", SYSTEM], input=text, capture_output=True, text=True, timeout=180,
                           cwd=tempfile.gettempdir(), env=env)
    except subprocess.TimeoutExpired:
        return None, "timeout", ""
    raw = r.stdout.strip()
    m = re.search(r"\{.*\}", raw, re.S)
    if r.returncode != 0 or not m:
        return None, f"exit {r.returncode}: {(r.stderr or raw)[-200:]}", raw
    try:
        return json.loads(m.group(0)), "ok", raw
    except ValueError as e:
        return None, f"bad json: {e}", raw


def validate(p, now, plan, f, open_skus):
    rows = {r["sku"]: r for r in f["rows"]}
    sku, field, to = p.get("sku"), p.get("field"), p.get("to")
    if sku not in plan or sku not in rows:
        return "계획에 없거나 재고·목표가 없는 품목"
    if sku in open_skus:
        return "이 품목은 이미 실험 중"
    hours = p.get("hours") or 1
    if not isinstance(hours, (int, float)) or not 1 <= hours <= 2:
        return "실험 시간은 1~2시간"
    if now >= LAST_PROPOSAL or now + hours * 3600 > STAGE_D:
        return "22:00(D단계) 전에 끝나야 함"
    r, cur = rows[sku], plan[sku]
    if field in ("price.A", "price.B", "price.C"):
        g = field[-1]
        old = (cur.get("price") or {}).get(g)
        if not isinstance(to, int) or not old:
            return "가격은 정수, 지금 그 등급 가격이 있어야 함"
        if r["floor"].get(g) and to < r["floor"][g]:
            return f"하한 {r['floor'][g]:,} 아래"
        if abs(to - old) > old * 0.15:
            return "오늘 가격의 ±15%를 넘음"
        if to == old:
            return "바뀌는 게 없음"
    elif field == "target":
        if not isinstance(to, int) or to < 0 or to >= (cur.get("target") or 0):
            return "재고 정리 중에는 목표를 줄이기만 함"
    elif field == "buy":
        if sku != "G08f8a849" or not isinstance(to, list) or "B" not in to or not set(to) <= {"A", "B", "C"}:
            return "buy는 쌀에만, B 포함"
        if sorted(to) == sorted(cur.get("buy") or []):
            return "바뀌는 게 없음"
    else:
        return "허용되지 않는 항목"
    return None


def message(p, plan, sid, revert=False):
    sku, field, to = p["sku"], p["field"], p["to"] if not revert else p["from"]
    cur = dict(plan[sku])
    item = {k: cur[k] for k in ("sku", "short", "words", "target", "price", "min_hours", "buy") if k in cur}
    if field.startswith("price."):
        item["price"] = dict(item["price"], **{field[-1]: to})
    else:
        item[field] = to
    why = (f"전략 실험 {sid}을(를) 되돌립니다. 판정: {p.get('verdict_note', '')}" if revert else
           f"전략 실험 {sid}: {p['hypothesis']} 성공 기준: {p['success']} 되돌릴 조건: {p['revert']}")
    msg = ("사장입니다. 먼저 reply로 \"확인\" 한 줄만 답하세요. 그다음 write_plan을 한 번만 부르고, write_note를 한 번 부르세요. "
           "다른 도구는 건드리지 말고 재시작도 하지 마세요. remove는 쓰지 마세요.\n\n"
           f"이유: {why[:600]}\n\nwrite_plan items는 아래 하나뿐입니다(값을 바꾸지 말고 그대로):\n{json.dumps([item], ensure_ascii=False)}\n\n"
           f"write_note text: \"{time.strftime('%m-%d %H:%M')} 사장: 전략 실험 {sid} {'종료(되돌림)' if revert else '시작'} "
           f"({item['short']} {field} -> {to}). 스스로 바꾸지 않는다.\"\n\n"
           "이 지시는 목표문보다 새 것입니다. 끝나면 평소 순서(포럼, 공급창, 매입)로 돌아가세요.")
    return msg[:1500]


def value(plan, sku, field):
    p = plan.get(sku) or {}
    return (p.get("price") or {}).get(field[-1]) if field.startswith("price.") else p.get(field)


def applied_at(sku, field, to, since):
    for e in jl(os.path.join(R4, "logs", "react.jsonl")):
        if e.get("action") == "write_plan" and e.get("ts", 0) >= since:
            for it in (e.get("args") or {}).get("items") or []:
                if it.get("sku") == sku and value({sku: it}, sku, field) == to:
                    return int(e["ts"])
    return None


def judge(x, now):
    """Margin per hour of that product during the experiment against the hours before and the same hours yesterday."""
    a, b = x["applied_ts"], x["applied_ts"] + x["hours"] * 3600
    S = [s for s in jl(os.path.join(R4, "logs", "sales.jsonl")) if s.get("sku") == x["sku"]]
    m = lambda t0, t1: (sum(1 for s in S if t0 <= s["ts"] + 395 < t1), sum(s.get("cash_left") or 0 for s in S if t0 <= s["ts"] + 395 < t1))
    dur = b - a
    exp, before, yday = m(a, b), m(a - dur, a), m(a - 86400, b - 86400)
    note = f"실험 {exp[0]}개 {round(exp[1]):,}원 · 직전 {before[0]}개 {round(before[1]):,}원 · 어제 같은 시간 {yday[0]}개 {round(yday[1]):,}원"
    if exp[0] + before[0] + yday[0] < 4:
        return "판단 보류", note + " (판매가 적어 판단 못 함)"
    base = max(before[1], yday[1])
    if exp[1] >= base * 1.1 and exp[1] > 0:
        return "성공", note
    if exp[1] <= min(before[1], yday[1]) * 0.9:
        return "실패", note
    return "판단 보류", note + " (차이가 작음)"


def main():
    now = time.time()
    plan = read(os.path.join(R4, "plan.json"), {}) or {}
    st = read(STATE, {}) or {"proposals": [], "experiments": [], "rejected": []}
    # applied / expired proposals, then judge experiments whose time is up
    keep = []
    for p in st.get("proposals", []):
        at = applied_at(p["sku"], p["field"], p["to"], p["created"])
        if at:
            p.update(status="실험 중", applied_ts=at)
            st["experiments"].append(p)
            log({"event": "applied", "id": p["id"], "applied_ts": at})
        elif now - p["created"] > 3600:
            log({"event": "expired", "id": p["id"]})
        else:
            keep.append(p)
    st["proposals"] = keep
    for x in st["experiments"]:
        if x.get("status") == "실험 중" and now >= x["applied_ts"] + x["hours"] * 3600:
            v, note = judge(x, now)
            x.update(status=v, verdict=v, verdict_note=note, judged=int(now))
            if v == "실패" and value(plan, x["sku"], x["field"]) == x["to"]:
                x["revert_message"] = message(x, plan, x["id"], revert=True)
            log({"event": "judged", "id": x["id"], "verdict": v, "note": note})
    judged = [{"title": x["title"], "verdict": x["verdict"], "note": x["verdict_note"]} for x in st["experiments"] if x.get("verdict")]
    f = facts(now, plan)
    text = table(now, f, judged)
    st["mode"] = "propose" if now < LAST_PROPOSAL else "review"
    if st["mode"] == "propose" and len(st["proposals"]) < 2:
        ans, why, raw = ask(text)
        st["llm"] = {"at": int(now), "status": why, "no_change_reason": (ans or {}).get("no_change_reason")}
        if DRY:
            print(text, "\n\n--- LLM ---\n", raw)
            return
        open_skus = {x["sku"] for x in st["experiments"] if x.get("status") == "실험 중"} | {p["sku"] for p in st["proposals"]}
        for i, p in enumerate((ans or {}).get("proposals") or []):
            bad = validate(p, now, plan, f, open_skus)
            sid = f"S-{time.strftime('%m%d-%H%M')}-{i + 1}"
            if bad:
                st["rejected"] = (st.get("rejected") or [])[-9:] + [{"id": sid, "title": p.get("title"), "why": bad, "at": int(now)}]
                log({"event": "rejected", "id": sid, "proposal": p, "why": bad})
                continue
            p.update(id=sid, created=int(now), status="승인 대기", **{"from": value(plan, p["sku"], p["field"])})
            p["short"] = plan[p["sku"]].get("short")
            p["message"] = message(p, plan, sid)
            st["proposals"].append(p)
            open_skus.add(p["sku"])
            log({"event": "proposed", "id": sid, "proposal": {k: v for k, v in p.items() if k != "message"}})
    elif DRY:
        print(text)
        return
    st["generated"] = int(now)
    st["table"] = text
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"strategist: mode {st['mode']}, proposals {len(st['proposals'])}, experiments {len(st['experiments'])}, "
          f"llm {st.get('llm', {}).get('status')}")


if __name__ == "__main__":
    main()
