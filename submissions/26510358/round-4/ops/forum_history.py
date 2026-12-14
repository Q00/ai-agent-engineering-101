"""Reconcile read-only evidence for one shop's shared forum slot. All output times are local."""
import json
import math
import re
from dataclasses import dataclass, field

from hermes_loop import tail_jsonl

GAP = 305


def post_id(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,18}", value):
        value = int(value)
    return value if type(value) is int and value > 0 else None


@dataclass
class History:
    ready: float = 0
    last_ad: float = 0
    replies: dict = field(default_factory=dict)

    def record(self, ts, thread):
        self.ready = max(self.ready, ts + GAP)
        if thread:
            self.replies[thread] = max(self.replies.get(thread, 0), ts)
        else:
            self.last_ad = max(self.last_ad, ts)

    def can_reply(self, now):
        return (now >= self.ready and len(self.replies) < 6
                and sum(ts > self.last_ad for ts in self.replies.values()) < 2)


def local_history(root, now):
    history = History()
    for step in tail_jsonl(root / "logs/react.jsonl", now - 3600):
        action, ts = step.get("action"), step["ts"]
        if action not in ("card_writer", "forum_reply") or not now-3600 < ts <= now:
            continue
        data = step.get("observation")
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                # Kit truncation can leave an incomplete JSON object.
                if re.search(r'"forum"\s*:\s*"posted"', data):
                    history.ready = max(history.ready, ts + GAP)
                continue
        if not isinstance(data, dict):
            continue
        result = data.get("result", data)
        if not isinstance(result, dict):
            continue
        error = str(result.get("error") or "")
        if result.get("status") == 429 or re.search(r"\b429\b", error):
            wait = re.search(r'wait"?\s*:\s*(\d+(?:\.\d+)?)', error)
            delay = float(wait[1]) + 5 if wait else GAP
            history.ready = max(history.ready, ts + (delay if math.isfinite(delay) else GAP))
        elif result.get("ok") is not False:
            if action == "card_writer" and result.get("forum") == "posted":
                history.record(ts, None)
            if action == "forum_reply" and isinstance(result.get("data"), dict) and post_id(result["data"].get("post")):
                history.record(ts, post_id((step.get("args") or {}).get("thread")))
    return history
