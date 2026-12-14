#!/usr/bin/env python3
"""The branch manager's messages for HQ (12-03, diagnosis: the manager said "진단 세션에 전달하겠습니다" with no way to do it).

The manager writes one line to notes.md with write_note: "[본사 전달] 사장님 원문: … / 요청: …" (hq/handbook.md, 요약). This
moves each new such line to hq/owner_requests.jsonl {at, from, text, owner_quote} and prints the new ones; the hourly HQ loop
runs it and forwards what it prints to the diagnosis session. Nothing is sent from here.

    python3 hq/owner_requests.py --dir <round-4>      (new lines as JSON, one a line)
    python3 hq/owner_requests.py --selftest
"""
import argparse, hashlib, json, re, tempfile, time
from pathlib import Path

TAG = "[본사 전달]"


def collect(root, now=None):
    root, now = Path(root), now or time.time()
    st_p, out_p = root / "hq" / "owner_requests_state.json", root / "hq" / "owner_requests.jsonl"
    try: seen = set(json.loads(st_p.read_text(encoding="utf-8")).get("seen") or [])
    except (OSError, ValueError): seen = set()
    try: lines = (root / "notes.md").read_text(encoding="utf-8").splitlines()
    except OSError: lines = []
    new = []
    for ln in lines:
        if TAG not in ln: continue
        h = hashlib.sha1(ln.encode()).hexdigest()[:16]
        if h in seen: continue
        seen.add(h)
        text = ln.split(TAG, 1)[1].strip()
        q = re.search(r"사장님 원문:\s*(.+?)(?:\s*/\s*요청:|$)", text)
        new.append({"at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "from": "지점장", "text": text[:600], "owner_quote": q.group(1).strip() if q else None})
    if new:
        with out_p.open("a", encoding="utf-8") as f: f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in new))
    st_p.write_text(json.dumps({"seen": sorted(seen)}), encoding="utf-8")
    return new


def selftest():
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "hq").mkdir()
        (Path(d) / "notes.md").write_text("다른 메모\n[본사 전달] 사장님 원문: 히트상품으로 / 요청: 카드 문구 변경\n", encoding="utf-8")
        a = collect(d, 1796260000)
        assert len(a) == 1 and a[0]["owner_quote"] == "히트상품으로" and a[0]["from"] == "지점장"
        assert collect(d, 1796260100) == []                                         # the same line is not sent twice
        with open(Path(d) / "notes.md", "a", encoding="utf-8") as f: f.write("[본사 전달] 요청: 된장 입고 알림 확인\n")
        b = collect(d, 1796260200)
        assert len(b) == 1 and b[0]["owner_quote"] is None
        assert len((Path(d) / "hq" / "owner_requests.jsonl").read_text(encoding="utf-8").splitlines()) == 2
    print("selftest ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dir"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest: selftest()
    else:
        for r in collect(a.dir): print(json.dumps(r, ensure_ascii=False))
