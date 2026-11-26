"""Build an inactive shop-kit candidate; does not install or restart the shop."""

import hashlib
from pathlib import Path
import sys

BASE = "801f4ea2aea6b249f128b627fcba3516408e8982167bb6783d9e6bdad0658fdd"
ANCHOR = "        threading.Thread(target=mind.loop, daemon=True).start()"
HOOK = '''
        # This private, operator-armed handoff is not an A2A or mini-app endpoint.
        import promo_shop_bridge
        def promo_forum_once():
            while True:
                try:
                    slot = d.parent / "promo-forum-private"
                    result = promo_shop_bridge.tick(slot, ctx, market.c)
                    if result.get("state") == "posted":
                        log(f"[promo-forum] posted #{result['post_id']}")
                except Exception as e:
                    log(f"[promo-forum] withheld: {type(e).__name__}")
                time.sleep(15)
        threading.Thread(target=promo_forum_once, daemon=True, name="promo-forum").start()
        log("[promo-forum] private handoff ready")
'''


def build(raw):
    if hashlib.sha256(raw).hexdigest() != BASE:
        raise ValueError("source does not match the inspected Aquarium kit")
    text = raw.decode("utf-8")
    if text.count(ANCHOR) != 1:
        raise ValueError("unexpected shop entrypoint")
    text = text.replace(ANCHOR, ANCHOR + HOOK.replace("\n", "\r\n" if "\r\n" in text else "\n"), 1)
    compile(text, "<staged-shop-kit>", "exec")
    return text.encode("utf-8")


if __name__ == "__main__":
    src, dst = map(Path, sys.argv[1:])
    data = build(src.read_bytes())
    with dst.open("xb") as f:
        f.write(data)
