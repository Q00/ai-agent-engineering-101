"""Prepare patched copies of the two promotion workers; never edit live files."""
import argparse
from pathlib import Path


EDITS = {
    "opportunity_radar.py": (
        ("from forum_reply_policy import build_queue\n",
         "from forum_reply_policy import build_queue\nfrom promo_clearance_campaign import handoff as clearance_handoff\n"),
        ("        if auto.is_file() and not paused.exists():\n            rq =",
         "        reply_queue = clearance_handoff(PROJ, handoff_dir, recent_posts, our_stock, "
         "reply_queue, int(time.time()), forum_window)\n"
         "        if auto.is_file() and not paused.exists():\n            rq ="),
    ),
    "promo_agent.py": (
        ("from promo_catalog import drafts as catalog_drafts\n",
         "from promo_catalog import drafts as catalog_drafts\nfrom promo_clearance_campaign import summary_interval\n"),
        ("        if part != 2 and now - summary < 900:\n",
         "        if part != 2 and now - summary < summary_interval(PROJ, slot, now):\n"),
    ),
}


def prepare(workers, output):
    for name, edits in EDITS.items():
        text = (workers / name).read_text(encoding="utf-8")
        for anchor, replacement in edits:
            if text.count(anchor) != 1 or replacement in text:
                raise ValueError(f"{name}: unexpected source around {anchor!r}")
            text = text.replace(anchor, replacement, 1)
        compile(text, name, "exec")
        (output / name).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workers", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    prepare(args.workers, args.output)
