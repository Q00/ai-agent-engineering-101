"""Customer-style check of matching (11-26): each request, including follow-ups that name items already bought or refused,
must get the wanted product first. Run: .venv/bin/python ops/test_match.py"""
import sys
import time
sys.path.insert(0, "ops")
from ask_shop import ask  # noqa: E402

FOLLOW = [  # (first message, follow-up, words the first offer must contain, words it must not)
    ("쌀 5kg 있나요?", "아까 쌀은 잘 받았습니다. 동서 둥굴레차 50T도 지금 실제 재고가 있나요?", ["둥굴레"], ["쌀"]),
    ("계란 20구 있나요?", "계란 20구은 기한이 21시간이라 구매하지 않을게요. 시금치와 둥굴레차는 필요한데", ["시금치", "둥굴레"], ["계란"]),
]
CASES = [
    ("동서 둥굴레차 50T 있소? 실제 재고와 오늘 가격 알려주시오", ["둥굴레"]),
    ("노르웨이산 자반고등어 1손(2미) 있나요?", ["고등어"]),
    ("농심 육개장 사발면 6컵 있나요?", ["육개장", "사발면", "라면", "없"]),
    ("콩나물 1kg(Gdd41552f) 한 개 필요합니다", ["콩나물"]),
    ("계란 20구 있나요?", ["계란"]),
    ("총각김치 2kg 있어요?", ["김치"]),
    ("시금치 1kg 있나요?", ["시금치"]),
]
bad = 0
for q, want in CASES:
    t, st, said, d = ask(8810, q, f"운영점검매칭{int(time.time()) % 10000}", 60)
    first = (d.get("name") or ((d.get("checkouts") or [{}])[0]).get("name") or "") if isinstance(d, dict) else ""
    ok = any(w in first for w in want) or ("없" in want and "없" in (said or "")[:60])
    bad += not ok
    print("OK " if ok else "BAD", q[:28], "->", first[:30] or (said or "")[:60])
for q1, q2, want, nope in FOLLOW:
    w = f"운영점검이어서{int(time.time()) % 10000}"
    ask(8810, q1, w, 60)
    t, st, said, d = ask(8810, q2, w, 60)
    first = (d.get("name") or ((d.get("checkouts") or [{}])[0]).get("name") or "") if isinstance(d, dict) else ""
    ok = any(x in first for x in want) and not any(x in first for x in nope)
    bad += not ok
    print("OK " if ok else "BAD", q2[:28], "->", first[:30] or (said or "")[:60])
print("bad", bad, "of", len(CASES) + len(FOLLOW))
