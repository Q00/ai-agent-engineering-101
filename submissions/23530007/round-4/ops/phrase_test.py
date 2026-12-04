#!/usr/bin/env python3
"""Customer-phrase test for our handler (user 11-27: "이런 문제가 없도록 하고싶어").

On 11-27 the handler answered "고등어 한 손 주세요" with an error line while two mackerel were held, read "고구마스틱"
as "고구마" and said none, put 부추 first for "총각김치, 신선한 걸로요" (the word 신선한 is in 부추's name), and added
checkouts for items nobody asked for. The agent's own tests passed every time. This test asks our live handler the way
customers do (phrases from requests.jsonl) and judges each answer against what we really hold:

  - never the error fallback ("잠시 확인이 늦었습니다", "한 번 더 말씀해") and never slower than 5 s;
  - if we hold the asked item in grade A/B, the first offer is that item and not grade C;
  - if we hold none, the answer says so and offers no other product as checkout 1 (a "(비슷한 것)" line is allowed);
  - "C 빼고"/"C등급은 빼고" never gets a C offer; the certificate question gets an answer, not "찾으시는 물건은 없습니다".

The expected item is matched by a word in the catalog name (our judgement, not the handler's matcher).
    .venv/bin/python ops/phrase_test.py            run all cases, print failures, write logs/phrase_test.jsonl
watch.py runs it every 30 minutes and right after any handler tool is forged; a regression is told to the agent.
"""
import base64
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402
from ask_shop import ask  # noqa: E402

SENDER = "운영점검"
ERR = re.compile(r"잠시 확인이 늦었|한 번 더 말씀해|오류|error", re.I)
CASES = [
    ("계란 있어요?", ["계란"]),
    ("계란 20구 신선한 걸로요", ["계란"]),
    ("총각김치 있어요? 신선한 걸로요", ["총각김치"]),
    ("고등어 한 손 주세요", ["고등어"]),
    ("가자미 있어요?", ["가자미"]),
    ("시금치 1kg 주세요", ["시금치"]),
    ("취나물 있어요", ["취나물"]),
    ("우유 있어요? 아이 먹을 거라 C등급은 빼고요", ["우유"]),
    ("고구마스틱 하나 주세요", ["고구마스틱"]),
    ("삼겹살 500g 두 개요", ["삼겹살"]),
    ("쌀 5kg 있어요?", ["쌀 5kg"]),
    ("햅쌀 2kg 주세요", ["쌀 2kg"]),
    ("둥굴레차 있나요", ["둥굴레"]),
    ("생수 2리터 6병짜리 있어요?", ["생수 2L|생수 2리터"]),   # 11-28: "스파클 생수 2리터×6병" is right too
    ("스파게티면 있어요?", ["스파게티"]),
    ("사과 2kg 주세요", ["사과"]),
    ("콩나물 1kg 주세요", ["콩나물"]),
    ("칼국수 세트 있어요", ["칼국수"]),
    ("계란이랑 시금치 주세요", ["계란|유정란", "시금치"]),
    ("망고 있어요?", []),
    ("청소용 세제 있어요?", []),
    ("결제서 인증서에 grade가 null인데 A등급 맞아요?", "cert"),
    # 11-27 reply dictionary cases (ops/reply_dict.py intents)
    ("세탁세제 있어요?", []),
    ("과일 재고 수량 알려주세요", ("any", ["감귤", "사과", "망고"])),
    ("혼자 먹을 계란 작은 포장 있나요", ["계란"]),
    ("저녁 찌개에 넣을 두부 있어요?", ["두부"]),
    ("빵 있어요?", ("any", ["빵", "치아바타"])),
    ("떡볶이 있어요?", ["떡볶이"]),
    # 11-27 18:40: "C 빼고" was read as "drop the item C from the list"
    ("총각김치 C 빼고 주세요", ["총각김치"]),
    ("총각김치 떨이 있어요? C등급도 괜찮아요", "clear:총각김치"),
    # 11-27 20:05: C offered first lost customers (11% went elsewhere vs 5%)
    ("집에서 마실 차가 떨어져서 동서 둥굴레차 50T 찾고 있어요", ["둥굴레"]),
    ("고구마스틱은 C라 안 살게요. A나 B 있으면 주세요", ["고구마스틱"]),
    # 11-27 20:45: a quantity was filled with C while A/B were held (계란 3개 -> A 1 + C 2 with 5 A/B in stock)
    ("쌀 1개랑 계란 3개요", "qty:계란:3"),
]


# 12-02 owner (task #463): when the asked item is missing, show A/B items of the same kind, said as such. The rule
# below used to accept only "비슷한", so the handler's "없지만 같은 종류로 이것이 있습니다" failed here and the auto tasks
# (#466, #468) pushed the agent back while #463 pushed it forward (retold 15 times).
ALT = re.compile(r"비슷한|같은 종류")

def jwt_sku(tok):
    try:
        body = tok.split(".")[1]
        body += "=" * (-len(body) % 4)
        d = json.loads(base64.urlsafe_b64decode(body))
        c = d.get("cert") or {}
        c = c.get("cert") or c
        return c.get("sku") or d.get("sku") or d.get("item")
    except Exception:  # noqa: BLE001
        return None


def run(cfg, port=None, only=None):
    """only: a list of case sentences to ask again (a confirmation run; not written to logs/phrase_test.jsonl)."""
    port = port or 8810
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    names = {r[0]: r[1] for r in db.execute("select sku, name from catalog")}
    db.close()
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []

    def have(word, grades):
        # 11-28: the holds are read at the moment of the check, not once at the start of the run. A customer (or the
        # agent's own chain_check) who takes the last fresh unit during the run makes "있는데 안 냄" true by chance:
        # at 00:41 both 둥굴레차 cases failed that way (one B unit, on hold) and the agent was told to roll a tool back.
        holds = S.read_json(cfg["dir"] / "state" / "a2a_holds.json", {}) or {}
        t = time.time()
        held_units = {u for u, h in holds.items() if not isinstance(h, dict) or (float(h.get("until") or t + 1) > t
                      and not str(h.get("who") or "").startswith(SENDER))} if isinstance(holds, dict) else set()
        alts = [w.replace(" ", "") for w in word.split("|")]
        return [u for u in inv if any(a in (names.get(u.get("sku")) or "").replace(" ", "") for a in alts)
                and str(u.get("grade") or "")[:1] in grades and u.get("unit") not in held_units]
    out = []
    for text, want in CASES:
        if only is not None and text not in only:
            continue
        row = {"q": text, "ok": True, "why": []}
        try:
            # the clearance case asks under its own name: "C 빼고" earlier hides C from that sender for 30 min
            who = SENDER + "-떨이" if isinstance(want, str) and want.startswith("clear:") else SENDER
            took, state, said, data = ask(port, text, who, 30)
        except Exception as e:  # noqa: BLE001
            row.update(ok=False, why=[f"연결 실패 {type(e).__name__}"])
            out.append(row)
            continue
        cos = (data or {}).get("checkouts") or ([data] if (data or {}).get("checkout_jwt") else [])
        skus = [jwt_sku(c.get("checkout_jwt") or "") for c in cos]
        first = names.get(skus[0]) if skus and skus[0] else None
        row.update(took=round(took, 1), said=said[:300], offers=[names.get(s, s) for s in skus][:4])
        if ERR.search(said or ""):
            row["why"].append("오류 답")
        m_ = re.match(r"\s*([가-힣A-Za-z0-9 ]{2,20}?)(는|은)\s*지금 없습니다", said or "")
        if m_ and any(m_.group(1).replace(" ", "") in (n or "").replace(" ", "") for n in row["offers"]):
            row["why"].append(f"'{m_.group(1)}' 없다고 하고 같은 상품을 주문서로 냄")
        if re.search(r"G[0-9a-f]{8}", said or ""):
            row["why"].append("상품 코드(SKU)를 손님에게 보임")
        if took > 5:
            row["why"].append(f"느림 {took:.1f}초")
        if want == "cert":
            if "찾으시는 물건" in said and "없" in said:
                row["why"].append("인증서 질문에 '물건 없음'으로 답함")
        elif isinstance(want, str) and want.startswith("qty:"):
            _, w, n = want.split(":")
            lines = [ln for ln in (said or "").split("\n") if re.match(r"\s*\d+\)", ln) and w in ln]
            ab_lines = [ln for ln in lines if re.search(r"·\s*[AB]등급", ln)]
            need = min(int(n), len(have(w, ("A", "B"))))
            if len(ab_lines) < need:
                row["why"].append(f"'{w}' {n}개 중 A/B {len(ab_lines)}줄 (A/B {need}개 줄 수 있음, C로 채움)")
        elif isinstance(want, str) and want.startswith("clear:"):
            w = want.split(":", 1)[1]
            # 12-04 owner: C is sold only when it outlasts 12-13 (params clear.c_any_ratio_sku); other C waits for disposal,
            # so a C offer is expected only for a SKU on that list
            try:
                _cl = set(((json.loads((Path(__file__).resolve().parent / "params.json").read_text(encoding="utf-8"))
                            .get("clear") or {}).get("c_any_ratio_sku") or {}))
            except Exception:  # noqa: BLE001
                _cl = set()
            _skus = {u.get("sku") for u in have(w, ("C",))}
            if _skus and not (_skus & _cl):
                pass
            elif have(w, ("C",)) and not (data or {}).get("checkouts") and not (data or {}).get("checkout_jwt"):
                row["why"].append(f"'{w}' C 있는데 떨이 주문서 없음")
            elif have(w, ("C",)) and not re.search(r"·\s*C등급", said or ""):
                row["why"].append(f"'{w}' C 있는데 떨이로 C를 안 냄")
        elif isinstance(want, tuple) and want[0] == "any":
            words = want[1]
            ab = [w for w in words if have(w, ("A", "B"))]
            lines = [ln for ln in (said or "").split("\n") if re.match(r"\s*\d+\)", ln)]
            got = [w for w in words if any(w in (n or "") for n in row["offers"]) or any(w in ln for ln in lines)]
            if ab and not got:
                row["why"].append(f"{'/'.join(words)} 중 A/B 보유({', '.join(ab)})인데 안 냄")
            if re.search(r"(수량|용량|상태)(는|은)? 지금 없", said or ""):
                row["why"].append("'수량' 같은 말을 상품으로 읽음")
        else:
            for w in want:
                ab = have(w, ("A", "B"))
                anyc = have(w, ("C",))
                lines = [ln for ln in (said or "").split("\n") if re.match(r"\s*\d+\)", ln)]   # numbered offers in the text too
                alts = [x.replace(" ", "") for x in w.split("|")]
                offered = [n for n in row["offers"] if n and any(a in n.replace(" ", "") for a in alts)] + \
                          [ln for ln in lines if any(a in ln.replace(" ", "") for a in alts)]
                if ab and not offered:
                    row["why"].append(f"'{w}' A/B {len(ab)}개 있는데 안 냄")
                # owner 12-03 13:50: a missing item gets a restock promise + 3%, never another product (task #472),
                # so "비슷한"/"같은 종류" no longer excuses an offer of something else
                if not ab and not anyc and first and len(want) == 1 and w.replace(" ", "") not in first.replace(" ", ""):
                    row["why"].append(f"'{w}' 없는데 다른 상품({first[:12]})을 1번 주문서로")
            g1 = str((cos[0] or {}).get("grade") or "")[:1] if cos else ""
            if g1 == "C" and any(have(w, ("A", "B")) for w in want) and not re.search(r"떨이|처분|싸게|싼\s*거|마감", text):
                row["why"].append("A/B 있는데 C가 1번")
            if want and first and not any(a.replace(" ", "") in first.replace(" ", "") for w in want for a in w.split("|")) \
                    and any(have(w, ("A", "B")) for w in want):
                row["why"].append(f"1번이 엉뚱한 상품({first[:12]})")
            if re.search(r"C\s*등급?\S*\s*(은|는)?\s*빼", text) and re.search(r"·\s*C등급", said):
                row["why"].append("C 빼달라는데 C를 냄")
            if not want and first:
                row["why"].append(f"없는 품목에 다른 상품({first[:12]})을 주문서로")
        row["ok"] = not row["why"]
        out.append(row)
    res = {"ts": int(time.time()), "passed": sum(r["ok"] for r in out), "total": len(out), "cases": out}
    if only is None:
        with open(cfg["dir"] / "logs" / "phrase_test.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(res, ensure_ascii=False) + "\n")
    return res


if __name__ == "__main__":
    r = run(S.config())
    print(f"통과 {r['passed']}/{r['total']}")
    for c in r["cases"]:
        if not c["ok"]:
            print(f"  ✗ {c['q']}  →  {', '.join(c['why'])}  | {c.get('said', '')[:90]!r}")
