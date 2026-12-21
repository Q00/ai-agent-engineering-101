"""Operator check of the agent's people.db (goal 12): are the inferences real, timed, scored and written up?
Writes ops/people_check.json and ops/PEOPLE_CHECK.md; health.py shows the failing items to the agent.

    python -I -X utf8 people_check.py
"""
import re, os, sys, json, sqlite3, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ops_common import AGENT, OPS

TALKED = ["최혜린-7c3f", "안월희-ed43", "최규숙-40b0", "공은정-6c74", "박민정-2f84", "김경천-019d", "김순자-ab0e",
          "김옥선-50ee", "유효숙-6df5", "김기영-c77c", "김유민-8676", "김기성-2639", "김양진-2e73", "이계숙-615c"]
PENALTY = {"유효숙-6df5": -15, "김유민-8676": -15, "김기영-c77c": -15, "최혜린-7c3f": -15, "김양진-2e73": -10}
GENERIC = ("이어갈 가치", "우리 가게 관심")
TEMPLATE = ("관련 생활인", "필요 가능성")   # 12-07: short but empty values, the same sentence for everyone
VILLAGE_KINDS = ("thinking", "생각", "feeling", "기분", "lives_in", "동네", "village")


def cols(db, t):
    return [r[1] for r in db.execute(f"PRAGMA table_info({t})")]


def example(raw, codes, empty, full):
    """12-07: the agent's memory rewrites dropped the operator's fix notes, so the check itself names one failing row
    and what a good value looks like (HEALTH.md shows this every run)."""
    bought = [r for r in full if r[1] == "필요" and "샀" in str(r[3])]
    # 12-08: a v13 run wrote '박윤미' beside '박윤미-8568'; the keyed row kept its old sku code
    keyless = [r for r in full if not re.search(r"-[0-9a-f]{4}$", str(r[0]))]
    for rows, fix in ((keyless, "사람 키는 '이름-4자리' 그대로 쓰고 번호 없는 줄은 지운 뒤 그 사람을 다시 돌린다"),
                      (raw,"좋아함은 상품 이름 상위 3개(이름 앞 글은 마지막 ': '·'] ' 뒤만), 40자 안"),
                      (codes, "이름을 모르는 sku는 빼고 이름만"),
                      (bought, "근거 글에 '샀'이 있으면 이미 산 것이라 필요가 아니다"),
                      (empty, "물건·사람을 문장 뜻으로 정한다")):
        if rows:
            r = rows[0]
            return f". 예: {r[0]} {r[1]}='{str(r[2])[:60]}' → {fix} (people_evidence 코드를 forge_tool edits로 고친다)"
    return ""

def check():
    p = AGENT / "data" / "people.db"
    if not p.exists():
        return [{"item": "people.db", "ok": False, "why": "data/people.db가 없다"}]
    db = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    tables = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
    out, now = [], time.time()

    # 1) traits carry content, not one generic sentence
    if "traits" in tables:
        rows = db.execute("select person, trait, value from traits").fetchall()
        real = [r for r in rows if not any(g in f"{r[1]} {r[2]}" for g in GENERIC)]
        per = {}
        for r in real:
            per.setdefault(r[0], set()).add(r[1])
        rich = [x for x in TALKED if len(per.get(x, ())) >= 2]
        out.append({"item": "추론", "ok": len(rich) >= 10,
                    "why": f"대화한 14명 중 내용 있는 trait 2종 이상인 사람 {len(rich)}명 (전체 trait {len(rows)}줄, 일반 문장 아닌 것 {len(real)}줄)"})
        # quality: a trait is a short conclusion with exact evidence ids, not a pasted post, JSON or SKU code list
        full = db.execute("select person, trait, value, evidence from traits").fetchall()
        # 12-08: short values that still carry a pasted post prefix ('"text": "[ddolcom 만물상] ...: ') and lists with
        # one bare sku code ('G36ca7485 6회') slipped past the length and two-code rules; a 필요 taken from a post
        # where the person already bought it ('샀') now fails the check too
        raw = [r for r in full if len(str(r[2])) > 120 or str(r[2]).lstrip().startswith("{")
               or '"text"' in str(r[2]) or re.search(r"\[[^\]]*\] [^,]*: ", str(r[2]))]
        codes = [r for r in full if re.search(r"\bG[0-9a-f]{8}\b", str(r[2]))]
        bought = [r for r in full if r[1] == "필요" and "샀" in str(r[3])]
        vague = [r for r in full if not any(k in str(r[3]) for k in ("seq", "observed_at", "forum", "task", "village"))  # village <ts> 관측도 근거 번호로 인정
                 or str(r[3]).strip() in ("conversation/forum/village",)]
        empty = [r for r in full if any(k in str(r[2]) for k in TEMPLATE)]
        out.append({"item": "추론 품질", "ok": not raw and not codes and not empty and not bought
                    and not any(not re.search(r"-[0-9a-f]{4}$", str(r[0])) for r in full) and len(vague) <= len(full) * 0.2,
                    "why": f"trait {len(full)}줄 중 원문을 통째로 붙인 값 {len(raw)}줄, sku 코드 나열 {len(codes)}줄, 누구에게나 같은 틀 문장({'·'.join(TEMPLATE)}) {len(empty)}줄, 이미 산 것을 필요로 적은 줄 {len(bought)}줄, "
                           f"번호 없는 사람 키 {sum(not re.search(r'-[0-9a-f]{4}$', str(r[0])) for r in full)}줄, "
                           f"근거 번호(seq·observed_at·forum id·task·village) 없는 줄 {len(vague)}줄. trait 값은 짧은 결론, 원문 인용과 번호는 evidence에"
                           + example(raw, codes, empty, full)})
    else:
        out.append({"item": "추론", "ok": False, "why": "traits 표가 없다"})

    # 2) facts.ts is when it happened
    if "facts" in tables:
        c = cols(db, "facts")
        rows = db.execute(f"select ts, kind, source from facts").fetchall()
        bad = [r for r in rows if not isinstance(r[0], (int, float)) or r[0] < 1.79e9 or r[0] > now + 60]
        saved = [r for r in rows if isinstance(r[0], (int, float)) and abs(r[0] - os.path.getmtime(p)) < 600]
        out.append({"item": "시각", "ok": not bad and len(saved) <= len(rows) * 0.2,
                    "why": f"facts {len(rows)}줄 중 시각이 범위 밖 {len(bad)}줄, 저장 시각과 같은 줄 {len(saved)}줄"})
        kinds = {str(r[1]) for r in rows}
        srcs = [str(r[2]) for r in rows]
        other_buys = sum(1 for r in rows if "seq" in str(r[2]) and "54184" not in str(r[2]))
        village = sum(1 for r in rows if any(k in f"{r[1]} {r[2]}" for k in VILLAGE_KINDS))
        people = {r[0] for r in db.execute("select distinct person from facts")}
        out.append({"item": "근거 폭", "ok": other_buys > 0 and village > 0,
                    "why": f"사람 {len(people)}명, 종류 {sorted(kinds)[:8]}, 다른 가게 구매 근거 {other_buys}줄, 마을 관측 근거 {village}줄"})
    else:
        out += [{"item": "시각", "ok": False, "why": "facts 표가 없다"}, {"item": "근거 폭", "ok": False, "why": "facts 표가 없다"}]

    # 3) penalties for the customers we confused / who could not pay
    if "affinity_log" in tables:
        miss = []
        for person, delta in PENALTY.items():
            got = db.execute("select count(*) from affinity_log where person=? and delta<0", (person,)).fetchone()[0]
            if not got:
                miss.append(f"{person}({delta})")
        out.append({"item": "감점", "ok": not miss, "why": "빠진 감점: " + (", ".join(miss) if miss else "없음")})
    else:
        out.append({"item": "감점", "ok": False, "why": "affinity_log 표가 없다"})

    # 4) portraits written by the mind
    if "portraits" in tables:
        have = {r[0] for r in db.execute("select distinct person from portraits")}
        done = [x for x in TALKED if x in have]
        out.append({"item": "인물 글", "ok": len(done) >= 14,
                    "why": f"대화한 14명 중 인물 글 {len(done)}명 (전체 {len(have)}명)"})
    else:
        out.append({"item": "인물 글", "ok": False, "why": "portraits 표가 없다"})

    # 5) favorite shops (12-08 operator, goal 12): top shops by name from the ledger, plus what they said about shops
    if "traits" in tables:
        try:
            idb = sqlite3.connect(f"file:{AGENT / 'data' / 'intel.db'}?mode=ro", uri=True)
            names = [r[0] for r in idb.execute("select name from shops") if r[0]]
        except sqlite3.Error:
            names = []
        fav = dict(db.execute("select person, value from traits where trait='좋아하는 가게'").fetchall())
        mood = {r[0] for r in db.execute("select person from traits where trait='가게 기분'")}
        good = [x for x in TALKED if x in fav and "http" not in str(fav[x]) and any(n in str(fav[x]) for n in names)]
        bad = [x for x in TALKED if x in fav and x not in good]
        why = (f"대화한 14명 중 trait '좋아하는 가게'가 가게 이름(intel.db shops)으로 적힌 사람 {len(good)}명, "
               f"'가게 기분' {len([x for x in TALKED if x in mood])}명 (전체 '좋아하는 가게' {len(fav)}명)")
        if bad:
            why += f". 예: {bad[0]}='{str(fav[bad[0]])[:60]}' → 주소가 아니라 가게 이름과 횟수로"
        elif not good:
            why += (". 장부 settle의 data.shop 주소를 data/intel.db shops(name, url)로 이름으로 바꿔 사람마다 세고, "
                    "상위 3곳을 '가게 이름 n회'로 trait '좋아하는 가게'에 쓴다 (people_evidence 또는 people_infer에 더한다)")
        out.append({"item": "좋아하는 가게", "ok": len(good) >= 10, "why": why})
    return out


def main():
    res = check()
    OPS.mkdir(parents=True, exist_ok=True)
    (OPS / "people_check.json").write_text(json.dumps({"ts": int(time.time()), "checks": res}, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    lines = [f"# 도감 점검 (운영자, {time.strftime('%m-%d %H:%M')}): 목표 12가 실제로 되었는가"]
    lines += [f"- {'통과' if r['ok'] else '미흡'} {r['item']}: {r['why']}" for r in res]
    (OPS / "PEOPLE_CHECK.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
