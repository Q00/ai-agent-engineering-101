#!/usr/bin/env python3
"""Customer-style test of multi-item orders against the live shop (no payment is made).

    .venv/bin/python ops/test_multi_order.py            run every case, print PASS/FAIL per case
    .venv/bin/python ops/test_multi_order.py --only 7   run one case

Each case writes to our own A2A endpoint as a customer would (ops/ask_shop.py) and checks the reply:
  - one checkout per requested item that we stock (data.checkouts, or the single data.checkout_jwt)
  - each checkout's product matches a requested word, units are all different, price <= list price
  - items we do not stock are named as missing; greetings and filler words are never named as missing
  - follow-ups in the same conversation ("1번이랑 3번", "전부", "계란만", "우유 빼고") return the right checkouts
The handler holds every offered unit for 240 s, so the run keeps about 40 units off other customers for 4 minutes.
"""
import argparse
import base64
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ask_shop import ask  # noqa: E402

WORDS = {  # requested word -> words that may appear in the product name
    "쌀": ["쌀", "백미", "현미"], "계란": ["계란", "유정란", "특란", "대란", "구운계란"], "김치": ["김치"],
    "우유": ["우유"], "생수": ["생수", "샘물", "워터"], "라면": ["라면"], "사과": ["사과"], "감자": ["감자"],
    "양파": ["양파"], "콩나물": ["콩나물"], "시금치": ["시금치"], "고등어": ["고등어"], "가자미": ["가자미"],
    "두유": ["두유"], "요거트": ["요거트"],
}
FILLER = ["안녕", "그리고", "있어요", "있나요", "주세요", "필요", "혹시", "목록", "오늘", "저녁", "하려고"]

# (id, title, [(message, expected words with a checkout, expected missing words, expected checkout count or None)])
CASES = [
    (1, "쉼표+이랑", [("쌀이랑 계란, 김치 필요해요", ["쌀", "계란", "김치"], [], 3)]),
    (2, "하고", [("계란하고 우유 주세요", ["계란", "우유"], [], 2)]),
    (3, "쉼표만, 질문형", [("생수, 라면, 사과 있나요?", ["생수", "라면", "사과"], [], 3)]),
    (4, "및", [("감자 및 양파 주세요", ["감자", "양파"], [], 2)]),
    (5, "슬래시, 없는 품목 섞임", [("콩나물/시금치/망고", ["콩나물", "시금치"], ["망고"], 2)]),
    (6, "SKU 코드로", [("SKU G0011e806 이랑 G36ca7485 주세요", ["우유", "사과"], [], 2)]),
    (7, "같은 물건 2개", [("계란 2개 주세요", ["계란"], [], 2)]),
    (8, "품목별 수량", [("쌀 1개랑 계란 3개요", ["쌀", "계란"], [], 4)]),
    (9, "영어", [("Can I get rice and eggs?", ["쌀", "계란"], [], 2)]),
    (10, "인사+없는 품목 2개", [("안녕하세요, 쌀이랑 계란이랑 두부, 그리고 망고 있어요?", ["쌀", "계란"], ["망고"], None)]),
    (11, "영수증 요청 함께", [("고등어랑 가자미 각각 하나씩이요. 서명된 결제 영수증도 부탁드려요", ["고등어", "가자미"], [], 2)]),
    (12, "줄바꿈 목록", [("장보기 목록:\n- 우유\n- 계란\n- 사과", ["우유", "계란", "사과"], [], 3)]),
    (13, "문장 속 품목", [("오늘 저녁 김치찌개 하려고 하는데 김치랑 두부랑 대파 있어요?", ["김치"], ["대파"], None)]),
    (14, "후속 선택", [
        ("쌀이랑 계란, 우유 주세요", ["쌀", "계란", "우유"], [], 3),
        ("1번이랑 3번 주세요", ["쌀", "우유"], [], 2),
        ("전부 살게요", ["쌀", "계란", "우유"], [], 3),
        ("계란만 주세요", ["계란"], [], 1),
        ("우유 빼고 주세요", ["쌀", "계란"], [], 2),
    ]),
]


def claims(jwt):
    p = jwt.split(".")[1]
    p += "=" * (-len(p) % 4)
    return json.loads(base64.urlsafe_b64decode(p))


def checkouts(data):
    rows = [r for r in (data.get("checkouts") or []) if isinstance(r, dict)]
    if not rows and data.get("checkout_jwt"):
        rows = [{k: data.get(k) for k in ("sku", "name", "price", "list_price", "checkout_jwt")}]
    out = []
    for c in rows:
        try:
            cl = claims(c["checkout_jwt"])
        except Exception as e:  # noqa: BLE001
            out.append({"name": c.get("name"), "error": f"bad jwt: {e}"})
            continue
        out.append({"name": c.get("name") or "", "sku": cl.get("item"), "unit": cl.get("unit"), "price": cl.get("price"),
                    "said_price": c.get("price"), "list": c.get("list_price")})
    return out


def one_checkout():
    """params.reply.one_checkout (owner 11-28 14:20): the reply carries ONE checkout (item 1 or the chosen number) and
    names the other items as a numbered list. 12-01 check: 2-item replies sold 0.33/0.27 per reply with it vs 0.20
    before (680/350 vs 2,354 replies), so the test grades that mode instead of failing it."""
    try:
        p = json.loads((Path(__file__).resolve().parent / "params.json").read_text(encoding="utf-8"))
        return bool((p.get("reply") or {}).get("one_checkout"))
    except Exception:  # noqa: BLE001
        return False


def check(said, data, want, missing, count):
    problems = []
    cos = checkouts(data)
    if one_checkout():
        # one checkout + every other wanted item named in the reply's list
        hit = [w for w in want if any(any(k in (c.get("name") or "") for k in WORDS.get(w, [w])) for c in cos)]
        listed = [w for w in want if w not in hit and any(k in said for k in WORDS.get(w, [w]))]
        gone1 = [w for w in want if w not in hit and w not in listed]
        if count:
            count = 1
        want = hit if hit else want[:1]
        for w in gone1:
            if not any(w in ln and "없" in ln for ln in said.splitlines()):
                problems.append(f"'{w}' 목록에도 없음")
    # an item honestly named as out of stock ("김치: 지금 없음") is a right answer when the shelf ran out (real sales or
    # an earlier test's 240 s holds): it neither fails the case nor counts toward the expected checkouts
    gone = [w for w in want if any(w in ln and "없" in ln for ln in said.splitlines())
            and not any(any(k in (c.get("name") or "") for k in WORDS.get(w, [w])) for c in cos)]
    want = [w for w in want if w not in gone]
    if gone and count is not None:
        count = None if len(want) else 0
    if count is not None and len(cos) != count:
        problems.append(f"checkouts {len(cos)}개 (기대 {count})")
    for c in cos:
        if c.get("error"):
            problems.append(c["error"])
    units = [c.get("unit") for c in cos]
    if len(set(units)) != len(units):
        problems.append("같은 단위(unit)가 두 번 들어감")
    for w in want:
        if not any(any(k in (c.get("name") or "") for k in WORDS.get(w, [w])) for c in cos):
            problems.append(f"'{w}' 주문서 없음")
    for c in cos:
        if c.get("said_price") is not None and c.get("price") is not None and int(c["said_price"]) != int(c["price"]):
            problems.append(f"{c['sku']}: 말한 가격 {c['said_price']} != 서명 가격 {c['price']}")
        if c.get("list") and c.get("price") and int(c["price"]) > int(c["list"]):
            problems.append(f"{c['sku']}: 정가보다 비쌈")
    for w in missing:
        if w not in said:
            problems.append(f"없는 품목 '{w}' 안내 없음")
    if "eyJ" in said:
        problems.append("답 본문에 주문서 문자열이 있음(손님이 옮겨 적다 서명이 깨짐)")
    for line in said.splitlines():
        if "없" in line and any(f in line.split("없")[0] for f in FILLER):
            problems.append(f"인사/군말을 품목으로 봄: {line.strip()[:60]}")
    return problems, cos


def run_cases(port=8810, only=None):
    """Run the cases; returns one row per turn: {label, title, msg, took, ok, problems, checkouts, said}.
    ops/watch.py calls this after every new shop_a2a version (check_orders)."""
    stamp = time.strftime("%H%M%S")
    rows = []
    for cid, title, turns in CASES:
        if only and cid != only:
            continue
        sender = f"주문시험{stamp}-{cid}"
        for i, (msg, want, missing, count) in enumerate(turns):
            try:
                took, state, said, data = ask(port, msg, sender, 60)
            except Exception as e:  # noqa: BLE001
                took, said, data = 0.0, "", {}
                problems, cos = [f"연결 실패 {type(e).__name__}"], []
            else:
                # one checkout at a time (task #5, 11-25: copying long checkouts broke signatures): follow "다음"
                data = data if isinstance(data, dict) else {}
                rows_ = [r for r in (data.get("checkouts") or []) if isinstance(r, dict)] or ([data] if data.get("checkout_jwt") else [])
                follow = 0
                while count and len(rows_) < count and "다음" in (said or "") and follow < 6:
                    follow += 1
                    t2, _s2, said2, data2 = ask(port, "다음", sender, 60)
                    data2 = data2 if isinstance(data2, dict) else {}
                    more = [r for r in (data2.get("checkouts") or []) if isinstance(r, dict)] or ([data2] if data2.get("checkout_jwt") else [])
                    if not more:
                        break
                    rows_ += more
                    said = (said or "") + "\n" + (said2 or "")
                    took = max(took, t2)
                if follow:
                    data = {"checkouts": [{k: r.get(k) for k in ("sku", "name", "price", "list_price", "checkout_jwt")} for r in rows_]}
                problems, cos = check(said or "", data or {}, want, missing, count)
            if took > 5:
                problems.append(f"느림 {took:.1f}초")
            rows.append({"label": f"{cid}{'abcde'[i] if len(turns) > 1 else ''}", "title": title, "msg": msg,
                         "took": round(took, 1), "ok": not problems, "problems": problems, "checkouts": cos,
                         "said": said or ""})
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", type=int)
    ap.add_argument("--port", type=int, default=8810)
    a = ap.parse_args()
    rows = run_cases(a.port, a.only)
    for r in rows:
        print(f"[{'PASS' if r['ok'] else 'FAIL'}] {r['label']} {r['title']}: {r['msg']!r} ({r['took']:.1f}초)")
        for c in r["checkouts"]:
            print(f"       - {c.get('sku')} {(c.get('name') or '')[:28]} {c.get('price')}원 / 정가 {c.get('list')}")
        for p in r["problems"]:
            print(f"       ! {p}")
        if r["problems"]:
            print("       답: " + " / ".join(x.strip() for x in r["said"].splitlines())[:400])
    failed = sum(not r["ok"] for r in rows)
    print(f"\n실패 {failed}건")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
