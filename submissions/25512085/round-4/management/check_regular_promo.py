"""Read confirmed public output after switching to the regular catalog summary."""
import argparse
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from promo_clearance_handoff import KST, fetch, load
from promo_regular_catalog import CLEARANCE, MONEY, TITLE, WARRANTY, filter_replies


def evidence(root, since):
    project = root / "project"
    private = root / "promo-forum-private"
    catalog = project / "app/market-control/shop_catalog.json"
    now = int(time.time())
    queue = load(private / "reply-queue.json")["replies"]
    with closing(sqlite3.connect((private / "attempts.sqlite3").as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        roots = db.execute("SELECT post_id FROM promo_forum WHERE attempted>=? AND post_id IS NOT NULL "
                           "ORDER BY attempted", (since,)).fetchall()
        last_root = db.execute("SELECT max(attempted) FROM promo_forum").fetchone()[0] or 0
        last_reply = db.execute("SELECT max(attempted) FROM promo_forum_replies").fetchone()[0] or 0
    first = None
    for pid, in roots:
        raw = fetch(f"/api/forum?since={pid-1}&limit=8&role=shop")
        posts = raw if isinstance(raw, list) else raw.get("posts", [])
        p = next((p for p in posts if p.get("id") == pid and p.get("thread") is None
                  and p.get("role") == "shop"), None)
        if p and p["text"].splitlines()[1:2] == [TITLE]:
            text = p["text"]
            assert len(text) <= 900 and not MONEY.search(text) and not CLEARANCE.search(text)
            assert "보증" not in text.replace(WARRANTY, "", 1)
            first = dict(id=pid, at=datetime.fromtimestamp(p["ts"], KST).isoformat(),
                         first_lines=text.splitlines()[:2], chars=len(text))
            break
    draft = load(project / "app/promo/latest.json")
    is_regular = draft.get("latest_copy", "").splitlines()[1:2] == [TITLE] and not draft.get("error")
    counts = {r["sku"] for r in load(catalog)["rows"] if r["available_quantity"] > 0}
    shown = draft.get("shown_products", {}) if is_regular else {}
    return dict(first=first, earliest_next=datetime.fromtimestamp(max(last_root+900, last_reply+310), KST).isoformat(),
                catalog_count=len(counts), draft_count=len(shown), draft_matches_catalog=set(shown) == counts,
                draft_confirmed=bool(first and draft.get("latest_copy") == text),
                queued_clearance_replies=len(queue)-len(filter_replies(queue, catalog, now)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--wait", type=int, default=0)
    args = parser.parse_args()
    since = load(Path(__file__).with_name("receipt.json"))["start"]
    deadline = time.monotonic() + args.wait
    while True:
        result = evidence(args.root, since)
        if result["first"] or time.monotonic() >= deadline:
            print(json.dumps(result))
            break
        time.sleep(20)
