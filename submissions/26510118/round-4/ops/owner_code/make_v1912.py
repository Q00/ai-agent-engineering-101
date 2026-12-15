"""v19.12 (2026-12-14): the v19.11 loader plus one library, shop_orders, loaded last.

shop_orders wraps understand and _core: after each customer message it writes the parsed order sheet to
data/orders.jsonl (spec 15.0) and returns the reply untouched. This script pins its sha256 into a copy of the
v19.11 loader and writes the v19.12 loader. Run it in this folder; replay2.py then compares v19.11 with v19.12.
"""
import hashlib
from pathlib import Path

here = Path(__file__).parent
h = hashlib.sha256((here / "shop_orders.logic.py").read_bytes()).hexdigest()
old = (here / "shop_response_v1911loader.logic.py").read_bytes()
last = b"('shop_bstep','eb0af89ec1759ff5a302e67b477f048a4704c0b04062ecadc0f6896446a80bd7')"
assert old.count(last) == 1
new = old.replace(last, last + b",('shop_orders','" + h.encode() + b"')")
(here / "shop_response_v1912loader.logic.py").write_bytes(new)
print("shop_orders", h)
print("v19.12 loader", hashlib.sha256(new).hexdigest())
