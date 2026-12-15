"""Read-only live evidence for the clearance handoff and approved inventory load."""
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from promo_clearance_handoff import KST, TITLE, fetch, load

RID = "8913abdeb3e84bf2813cc28f7a109846"
SHA = "b6c6f51c6ecd4d750305c37bff494ae0100c16041fda798630033f2a64bc94d7"


def kst(stamp):
    return datetime.fromtimestamp(stamp, KST).isoformat() if stamp is not None else None


def public_post(post_id, thread):
    if post_id is None:
        return None
    raw = fetch(f"/api/forum?since={post_id - 1}&limit=8&role=shop")
    posts = raw if isinstance(raw, list) else raw.get("posts", [])
    return next((p for p in posts if p.get("id") == post_id and p.get("role") == "shop"
                 and p.get("thread") == thread), None)


def report(root):
    project = root / "project"
    workers = root / "client-app/workers"
    config = load(workers / "clearance-campaign.json")
    state_path = workers / "clearance-campaign-state.json"
    state = load(state_path) if state_path.is_file() else {}
    log = project / "logs"
    db_path = root / "promo-forum-private/attempts.sqlite3"
    now = int(time.time())
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        ids = {int(tid) for tid, _ in state.get("reply_candidates", [])}
        replies = [(tid, pid) for tid, pid in db.execute(
            "SELECT thread_id,post_id FROM promo_forum_replies WHERE attempted>=? "
            "AND post_id IS NOT NULL ORDER BY attempted", (config["start"],)) if tid in ids]
        morning = datetime.fromtimestamp(config["end"], KST).replace(hour=6).timestamp()
        roots = db.execute("SELECT post_id FROM promo_forum WHERE attempted>=? AND attempted<? "
                           "AND post_id IS NOT NULL ORDER BY attempted DESC LIMIT 8",
                           (int(morning), config["end"])).fetchall()
    first_reply = None
    for tid, pid in replies:
        p = public_post(pid, tid)
        if p and "마감특가 재고가 있어요" in p["text"]:
            first_reply = pid
            assert not re.search(r"\d[\d,.]*\s*(?:원|크레딧)|보증", p["text"])
            break
    morning_posts = []
    for pid, in reversed(roots):
        p = public_post(pid, None)
        if p:
            kind = "clearance" if TITLE in p["text"] else "summary"
            morning_posts.append(dict(id=pid, at=kst(p["ts"]), kind=kind))
    forge = root / "tool-forge/approved-forge"
    result = forge / "results" / f"{RID}.json"
    active = load(log / "tool_registry.json")["active"]["shop_inventory"]
    issued = None
    with (log / "forge.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("request_id") == RID and row.get("passed") is True and row.get("bundle_sha") == SHA:
                issued = kst(row["ts"])
    summary = load(forge / "shop-state/reservations.json")
    print(json.dumps(dict(
        checked=kst(now), started=kst(config["start"]),
        next_slot=kst(state.get("next_slot", config["first_slot"])) if now < config["end"] else None,
        candidates=state.get("candidates"), queued=state.get("queued"), state_at=kst(state.get("updated_at")),
        first_reply=first_reply, first_clearance=state.get("first_clearance_id"), morning_posts=morning_posts,
        v10=dict(id=RID, offer=(forge / "shop-inbox" / f"{RID}.json").is_file(),
                 result=load(result).get("status") if result.is_file() else None, forge_at=issued,
                 registry_version=active["version"], sha_matches=active.get("bundle_sha") == SHA),
        reservation_age=round(time.time() - summary["sampled_at"], 1),
        reservations=summary["active"], restock=load(project / "policy.json")["allow_restock"],
    )))


if __name__ == "__main__":
    report(Path(sys.argv[1]))
