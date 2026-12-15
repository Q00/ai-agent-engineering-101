"""Incremental public forum observations for the meta digest."""

from collections import Counter
import fcntl
import json
from pathlib import Path
import re
from urllib.request import urlopen

from market_metrics import HOUR, OURS

URL = "https://market.ourolabs.ai/api/forum"
LIMIT = 100
WINDOW = 6 * HOUR
FORUM_TOOLS = {"forum_post", "forum_watch", "card_writer"}
MENTION = re.compile(r"(?<![a-z0-9_-])lee-sungsoo(?![a-z0-9_-])", re.I)
TOPICS = {
    "등급": ("상등급", "c등급", "찜찜"),
    "가격": ("비싸", "비쌈"),
    "품절": ("없다", "품절"),
    "긍정": ("괜찮", "좋"),
}
COMPLAINT = re.compile(
    r"찜찜|비싸|비쌈|없다|품절|불만|실망|환불|속았|거짓|잘못|답이 없"
    r"|상등급[^.!?\n]{0,60}c\s*등급|c\s*등급[^.!?\n]{0,60}상등급",
    re.I,
)


def fetch(since, limit):
    with urlopen(f"{URL}?since={since}&limit={limit}", timeout=10) as response:
        page = json.load(response)
    if not isinstance(page, list):
        raise ValueError("expected a forum post array")
    previous = since
    for post in page:
        if type(post["id"]) is not int or post["id"] <= previous:
            raise ValueError("forum IDs must advance in ascending order")
        if type(post["ts"]) not in (int, float):
            raise ValueError("forum timestamp must be Unix seconds")
        previous = post["id"]
    return page


def bootstrap(head, start, get):
    """Find the cursor just before the time window using the ID/time order."""
    # Zero returns the newest posts, even with limit=1. Positive IDs page forward.
    lo, hi = 1, head["id"]
    while lo < hi:
        mid = (lo + hi) // 2
        page = get(mid, 1)
        if page and page[0]["ts"] < start:
            lo = mid + 1
        else:
            hi = mid
    return lo


def sync(path, start, get=None):
    """Return cached posts with complete coverage from start through this fetch."""
    get = fetch if get is None else get
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            state = {"from": None, "cursor": 0, "posts": []}
        head = get(0, 1)
        if not head:
            if state["cursor"]:
                raise ValueError("forum head missing after a prior successful fetch")
            return []
        head = head[0]
        cursor, posts = state["cursor"], state["posts"]
        if state["from"] is None or start < state["from"]:
            cursor, posts = bootstrap(head, start, get), []
            # Include the first public post when the requested window reaches the origin.
            if cursor == 1 and head["id"] == 1:
                posts, cursor = [head], head["id"]
            elif cursor == 1 and get(1, 1)[0]["ts"] >= start:
                # The API has no forward cursor before ID 1. Check for that row
                # in the latest page if the entire forum still fits in it.
                posts = [p for p in get(0, LIMIT) if p["id"] == 1]
        if cursor > head["id"]:
            raise ValueError("forum head is older than the cached cursor")
        posts = [p for p in posts if p["ts"] >= start]
        for _ in range(200):
            if cursor >= head["id"]:
                break
            page = get(cursor, LIMIT)
            if not page or page[-1]["id"] <= cursor:
                raise ValueError("forum pagination stopped before the head")
            posts.extend(p for p in page if p["ts"] >= start)
            cursor = page[-1]["id"]
        else:
            if cursor < head["id"]:
                raise ValueError("forum page limit reached before the head")
        if state["from"] != start or state["cursor"] != cursor:
            temporary = path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps({"from": start, "cursor": cursor, "posts": posts}, ensure_ascii=False),
                encoding="utf-8",
            )
            temporary.replace(path)
        return posts


def shop(post):
    return (post.get("owner") or post.get("author") or "").casefold()


def summarize(posts, start, end):
    """Count each post at most once per topic and each reply target at most once."""
    rows = [post for post in posts if start <= post["ts"] < end]
    shops = Counter(shop(p) for p in rows if p.get("role") == "shop" and shop(p))
    ours = [p for p in rows if p.get("role") == "shop" and shop(p) == OURS]
    mentions = [p for p in rows if p.get("role") == "buyer" and MENTION.search(p.get("text") or "")]
    texts = [(p.get("text") or "").casefold() for p in mentions]
    complaints = {p["id"] for p in mentions if COMPLAINT.search(p["text"])}
    replies = complaints.intersection(p.get("thread") for p in ours)
    return {
        "ours": len(ours),
        "top": sorted(shops.items(), key=lambda item: (-item[1], item[0]))[:5],
        "mentions": len(mentions),
        "topics": {k: sum(any(word in text for word in words) for text in texts) for k, words in TOPICS.items()},
        "repeats": len(ours) - len({(p.get("text") or "")[:30] for p in ours}),
        "complaints": len(complaints),
        "replied": len(replies),
    }


def measure(path, now, deploys):
    """Compare six-hour windows around the latest relevant active deployment."""
    deploy = max(
        (d for d in deploys if d.get("status") in ("kept", "watch")
         and d.get("ts") and d["ts"] <= now and FORUM_TOOLS.intersection(d.get("rebuild") or ())),
        key=lambda d: d["ts"],
        default=None,
    )
    anchor = deploy["ts"] if deploy else None
    start = min(now - 24 * HOUR, anchor - WINDOW) if anchor else now - 24 * HOUR
    try:
        posts = sync(path, start)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"error": type(exc).__name__}
    return {
        "as_of": now,
        "previous": summarize(posts, now - 2 * WINDOW, now - WINDOW),
        "recent": summarize(posts, now - WINDOW, now),
        "deployed_at": anchor,
        "deployed_version": deploy.get("version") if deploy else None,
        "before": summarize(posts, anchor - WINDOW, anchor) if anchor else None,
        "after": summarize(posts, anchor, anchor + WINDOW) if anchor and now >= anchor + WINDOW else None,
    }
