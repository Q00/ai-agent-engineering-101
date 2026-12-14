# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Submit a single authenticated message to the kit's private loopback miniapp."""

import http.client
import json
from pathlib import Path
import re
import stat
import sys


def send(text, root=Path("/round-4"), port=8800):
    if not text.strip() or len(text) > 2000 or len(text.splitlines()) != 1:
        raise ValueError("one nonempty line of at most 2000 characters is required")
    directory = root / ".kit"
    keyfile = directory / "app.key"
    info = keyfile.lstat()
    if directory.is_symlink() or not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
        raise ValueError("the miniapp credential must be a private regular file")
    code = keyfile.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{8,128}", code):
        raise ValueError("invalid miniapp credential")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=130)
    try:
        conn.request("POST", "/api/chat", json.dumps({"text": text, "user": "owner"}).encode(),
                     {"Content-Type": "application/json", "Cookie": "miniapp_access=" + code})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("miniapp rejected the request")
        reply = json.loads(response.read(65536)).get("reply")
    finally:
        conn.close()
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError("the miniapp returned no reply")
    safe = re.sub(r"https?://\S+|[\w-]{24,}[.\w-]*", "[가림]", reply.replace(code, "[가림]"))
    return " ".join(safe.split())[:160]


if __name__ == "__main__":
    try:
        print(json.dumps({"reply": send(sys.stdin.read(2001))}, ensure_ascii=False))
    except (OSError, ValueError, TypeError, AttributeError, http.client.HTTPException):
        print("R4 owner message failed or did not receive a reply.", file=sys.stderr)
        raise SystemExit(2) from None
