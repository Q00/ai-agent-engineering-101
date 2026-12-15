#!/usr/bin/env python3
"""Send the agent a message as its owner, through the mini app's chat, and print its answer.

    .venv/bin/python ops/tell.py "다음 창에는 쌀 5kg을 3개 더 사세요"
    .venv/bin/python ops/tell.py --file note.txt --timeout 200

The kit delivers it as "a person in your app (owner)", the only sender the goal treats as the owner. A message wakes
the agent at once. The agent may take a few minutes when it rebuilds a tool; with no answer inside --timeout the
message has still been delivered (see logs/agent-kit.log).

The app's access code is read from .kit/app.key and sent as the cookie a browser would hold; it is never printed.
"""
import argparse
import json
import sys
from pathlib import Path

import httpx

R4 = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("text", nargs="*", help="the message (joined with spaces)")
    ap.add_argument("--file", help="read the message from this file instead")
    ap.add_argument("--dir", default=str(R4), help="the agent folder (default: this round-4 folder)")
    ap.add_argument("--port", type=int, default=8800, help="the mini app's local port")
    ap.add_argument("--user", default="owner")
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("--routine", action="store_true", help="a simple message: do not call the heavy model for it")
    a = ap.parse_args()
    text = Path(a.file).read_text(encoding="utf-8") if a.file else " ".join(a.text)
    text = text.strip()
    if not text:
        sys.exit("tell.py: no message")
    if a.routine and not text.startswith("[사장·일상]"):   # watch.py check_events then does not count it as the owner speaking
        text = "[사장·일상] " + text
    if not a.routine:                                    # an instruction usually means judgement or tool work
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import escalate
            escalate.up("사장 지시: " + text[:120], source="owner")
        except Exception as e:
            print(f"[tell] 모델 올리기 실패 ({type(e).__name__}), 지시는 그대로 보냄")
    key_file = Path(a.dir) / ".kit" / "app.key"
    cookies = {"miniapp_access": key_file.read_text().strip()} if key_file.exists() else None
    try:
        r = httpx.post(f"http://127.0.0.1:{a.port}/api/chat", json={"text": text, "user": a.user}, cookies=cookies,
                       timeout=a.timeout)
    except httpx.TimeoutException:
        print(f"[tell] 전달됨. {a.timeout:g}초 안에 답이 없음 (도구를 고치는 중일 수 있음: tail logs/agent-kit.log)")
        return 0
    except httpx.HTTPError as e:
        sys.exit(f"[tell] 앱에 연결하지 못함 ({type(e).__name__}): kit가 떠 있는지 ops/run.sh status 로 확인")
    if r.status_code != 200:
        sys.exit(f"[tell] HTTP {r.status_code}: {r.text[:200]}")
    try:
        reply = r.json().get("reply")
    except (ValueError, AttributeError):
        reply = r.text[:500]
    print(reply if reply else "[tell] 전달됨. 에이전트가 글로 답하지 않음 (logs/agent-kit.log 확인)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
