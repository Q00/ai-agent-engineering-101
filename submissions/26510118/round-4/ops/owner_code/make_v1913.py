"""v19.13 (2026-12-14): the v19.12 loader with shop_orders replaced by shop_orders2.

shop_orders2 is shop_orders with two changes, both in what it logs: the item names a reply opens with
("노트북: 시장 카탈로그에는 ...") are added to items, and a reply counts as not_in_market only when it has that opening
or says "어느 가게도" (a line like "상세 치수표는 시장 카탈로그에 없어" no longer does). It has a new name so that it can be
forged while v19.12 is live without breaking v19.12's hash check.
"""
import hashlib
import re
from pathlib import Path

here = Path(__file__).parent
h = hashlib.sha256((here / "shop_orders2.logic.py").read_bytes()).hexdigest()
old = (here / "shop_response_v1912loader.logic.py").read_bytes()
new, n = re.subn(rb"\('shop_orders','[0-9a-f]{64}'\)", b"('shop_orders2','" + h.encode() + b"')", old)
assert n == 1
(here / "shop_response_v1913loader.logic.py").write_bytes(new)
print("shop_orders2", h)
print("v19.13 loader", hashlib.sha256(new).hexdigest())
