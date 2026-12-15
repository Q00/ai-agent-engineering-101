"""shop_refund v5 (the owner's call 12/1 19:00): a warranty refund returns the price the customer paid.

v4 refunded what the shop received from the sale, the price minus the market's sale fee (1% + 210), so each warranty
refund came back short by that fee (11/28 김창규 3,688, 11/29 주성진 1,176, 11/30 김현정 3,675). v5 keeps every check
of v4 (sealed settle and broken events, warranty window, the payment transfer on chain, the cash floor, one refund per
order) and only changes the amount sent: the settle event's `amount` (the price) instead of the received transfer.
The `unsettled` path (a payment for a unit that went to another buyer) is unchanged: there the market took no sale.
v4 is kept as shop_refund_v4.*.  Run: python make_refund_v5.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")
v4, t4 = rd("shop_refund.logic.py"), rd("shop_refund.test.py")
if h(v4).startswith("bd9b9a02"):
    wr("shop_refund_v4.logic.py", v4)
    wr("shop_refund_v4.test.py", t4)
v4 = rd("shop_refund_v4.logic.py")
assert h(v4).startswith("bd9b9a02")


def rep(s, old, new):
    assert s.count(old) == 1, old[:60]
    return s.replace(old, new)


v5 = rep(v4, "def digest(s):", "def full(x):return int(x['amount'])   # v5: the price the customer paid, not the amount after the sale fee\ndef digest(s):")
v5 = rep(v5, "  z=dict(order=order,tx=tx,amount=v//wei,to=src)\n",
         "  z=dict(order=order,tx=tx,amount=full(x),received=v//wei,to=src);v=full(x)*wei\n")
wr("shop_refund.logic.py", v5)
t5 = rep(t4, " assert run({'op':'scan','after':-501},kit)['error']=='bad_cursor'\n",
         " assert g['full']({'amount':346500,'shop_fee':3675})==346500 and g['full']({'amount':96669,'shop_fee':1176})==96669\n"
         " assert run({'op':'scan','after':-501},kit)['error']=='bad_cursor'\n")
wr("shop_refund.test.py", t5)
compile(v5, "v5", "exec")
for n in ("shop_refund.logic.py", "shop_refund.test.py", "shop_refund_v4.logic.py", "shop_refund_v4.test.py"):
    print(n, len(rd(n)), h(rd(n))[:8])
