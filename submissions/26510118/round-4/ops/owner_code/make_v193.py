"""v19.3: the PC's haggle floor opens to 1,200,000 (the user's call 11/30 16:00); its first offer stays 1,600,000.
A 1,600,000 checkout was not paid either, and in the market ledger none of the 8 PC customers created an order after
a PC checkout (each of our 63 paid sales had its order about 10 s after our checkout). Customers named budgets of
1.2M and 1.3M. shop_clearance2 holds (floor, first offer) for that one unit; the price ladder then goes
1,600,000 -> 1,400,000 -> 1,200,000, and a customer's own figure in between is taken. The forum shows the first
offer, so forum v6 does not change. The v19.2 loader is kept for a rollback.
Run: python make_v193.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")
a, b4, tp2, und, clr = (rd(n) for n in ("shop_core_a.logic.py", "shop_core_b4.logic.py", "shop_trial_price2.logic.py",
                                         "shop_understand3.logic.py", "shop_clearance.logic.py"))
assert h(clr).startswith("d1ffc137")


def rep(s, old, new, cnt=1):
    assert s.count(old) == cnt, (old[:70], s.count(old))
    return s.replace(old, new)


clr2 = rep(clr, "CLEAR={('G9718023b',1681498):1600000}", "CLEAR={('G9718023b',1681498):(1200000,1600000)}")
clr2 = rep(clr2, " if x and v and x<=u.get('list_price',0):return x,x\n", " if x and v and x[0]<=x[1]<=u.get('list_price',0):return x\n")
wr("shop_clearance2.logic.py", clr2)
ct = rd("shop_clearance.test.py")
ct = rep(ct, "Path('tools/'+n+'/logic.py')", "Path('tools/'+n+'/logic.py')")
ct = rep(ct, "==(1600000,1600000),h", "==(1200000,1600000),h")
wr("shop_clearance2.test.py", ct)
pm = rd("shop_clearance.permission.yml")
pm = rep(pm, "name: shop_clearance\n", "name: shop_clearance2\n")
pm = rep(pm, "(주인 쪽 v19.2: 조립 PC G9718023b 원가 1,681,498원 1대만 첫 제시·하한 1,600,000원, 다른 상품은 그대로)",
         "(주인 쪽 v19.3: 조립 PC G9718023b 원가 1,681,498원 1대만 첫 제시 1,600,000원·흥정 하한 1,200,000원, 다른 상품은 그대로)")
wr("shop_clearance2.permission.yml", pm)
compile(a + b4 + tp2 + und + clr2, "v193", "exec")

loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{h(a)}'),('shop_core_b4','{h(b4)}'),('shop_trial_price2','{h(tp2)}'),('shop_understand3','{h(und)}'),('shop_clearance2','{h(clr2)}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
cur = rd("shop_response.logic.py")
if h(cur).startswith("4e4e054b"):
    wr("shop_response_v192loader.logic.py", cur)      # rollback to v19.2
wr("shop_response.logic.py", loader)
for f in ("shop_clearance2.logic.py", "shop_clearance2.test.py", "shop_clearance2.permission.yml", "shop_response.logic.py",
          "shop_response_v192loader.logic.py"):
    print(f, len(rd(f)), h(rd(f))[:8])
