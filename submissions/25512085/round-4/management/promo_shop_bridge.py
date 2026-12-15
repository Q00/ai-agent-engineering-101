"""Shop-side one-shot forum adapter. No request is sent unless the owner arms an exact draft."""

import hashlib
import hmac
import json
from contextlib import closing
from pathlib import Path
import sqlite3
import stat
import time

from promo_forum_stage import dispatch


def read_arm(path):
    """The parent directory must be writable only by the operator and the shop."""
    if path.is_symlink():
        raise ValueError("unexpected handoff link")
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("handoff must be a regular file")
    with path.open("rb") as stream:
        raw = stream.read(8193)
    if len(raw) > 8192:
        raise ValueError("oversize handoff")
    obj = json.loads(raw)
    if not isinstance(obj, dict) or set(obj) != {"text", "approved_at", "sha256"}:
        raise ValueError("wrong handoff schema")
    text, digest, approved_at = obj["text"], obj["sha256"], obj["approved_at"]
    if not isinstance(text, str) or text != text.strip() or not isinstance(digest, str):
        raise ValueError("invalid approved text")
    if not hmac.compare_digest(hashlib.sha256(text.encode()).hexdigest(), digest):
        raise ValueError("approved text changed")
    return text, approved_at


def shop_send(ctx, client, text):
    """Use the official shop's current in-memory credential, never the promo worker's."""
    url = "https://market.ourolabs.ai"
    if ctx.get("name") != "온종일마트" or ctx.get("market", "").rstrip("/") != url:
        raise ValueError("wrong market identity")
    token = (ctx.get("tokens") or {}).get("shop")
    if not token:
        raise ValueError("shop not joined")
    response = client.post(url + "/api/forum", json={"text": text},
                           headers={"Authorization": "Bearer " + token},
                           follow_redirects=False, timeout=8)
    if response.status_code != 200:
        return None
    result = response.json()
    return result.get("post") if isinstance(result, dict) else None


def tick(directory, ctx, client, *, now=None):
    """Preview by omission: a draft on the promo screen is not an armed request."""
    directory = Path(directory)
    arm = directory / "approved.json"
    if not directory.is_dir() or not arm.exists():
        return {"state": "idle"}
    try:
        text, approved_at = read_arm(arm)
        with closing(sqlite3.connect(directory / "attempts.sqlite3", timeout=2)) as db:
            return dispatch(db, text, approved_at, active=True,
                            send=lambda copy: shop_send(ctx, client, copy),
                            now=int(time.time()) if now is None else now)
    except (OSError, RuntimeError, ValueError, sqlite3.Error):
        return {"state": "withheld"}
