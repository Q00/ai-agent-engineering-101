"""Build a regular-only promotion cutover from the live worker sources."""
import argparse
from pathlib import Path


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"unexpected source around {old!r}")
    return text.replace(old, new)


def build(workers, stage):
    agent = (workers / "promo_agent.py").read_text(encoding="utf-8")
    agent = replace(agent, "from promo_clearance_campaign import summary_interval\n", "")
    agent = replace(agent, "summary_interval(PROJ, slot, now)", "900")
    start = agent.index('    else:\n        print("[promo] catalog stale or unavailable;')
    end = agent.index("    if not copy or len(copy)", start)
    agent = agent[:start] + "    else:\n        return 20  # No partial or stale fallback for the regular list.\n" + agent[end:]
    radar = (workers / "opportunity_radar.py").read_text(encoding="utf-8")
    radar = replace(radar, "from promo_clearance_campaign import handoff as clearance_handoff",
                    "from promo_regular_catalog import filter_replies")
    radar = replace(radar, "clearance_handoff(PROJ, handoff_dir, recent_posts, our_stock, "
                    "reply_queue, int(time.time()), forum_window)",
                    'filter_replies(reply_queue, MC_DIR / "shop_catalog.json", int(time.time()))')
    catalog = (workers / "promo_catalog.py").read_text(encoding="utf-8")
    catalog = catalog[:catalog.index("def drafts(")] + '''def drafts(catalog, stock, header, closing, safe, limit=900, *,
           notices=None, urgent_hours=18):
    import time
    from promo_regular_catalog import regular_drafts
    return regular_drafts(catalog, stock, header, closing, safe, label, ICONS, int(time.time()),
                          limit, notices=notices)
'''
    for name, text in (("promo_agent.py", agent), ("opportunity_radar.py", radar), ("promo_catalog.py", catalog)):
        compile(text, name, "exec")
        (stage / name).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workers", type=Path)
    parser.add_argument("stage", type=Path)
    args = parser.parse_args()
    build(args.workers, args.stage)
