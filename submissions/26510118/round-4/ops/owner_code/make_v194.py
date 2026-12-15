"""v19.4: the four main lines no longer carry accumulated holding in their floor (the user's call 12/4 10:40).

A main-line unit's floor was cost + fee + holding so far; holding is 0.5% of cost an hour, so after a few days the
floor passes the list price, bounds() returns nothing and the unit can never be offered again (12/4: a C-grade dryer,
cost 498,405, 113 hours, floor about 811,000 against list 767,250). Holding already paid is sunk; the trial items
dropped it from their floor on 11/29 for the same reason. shop_trial_price3 = shop_trial_price2 with the main-line
floor = cost + fee + 3% (as the other items after 24 hours). Before the first markdown (24 h) the floor is still the
80% haggle base, so young units price exactly as before. The loader takes shop_trial_price3 in place of
shop_trial_price2; the v19.3 loader is kept for a rollback.
Run: python make_v194.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")
a, b4, tp2, und, clr2 = (rd(n) for n in ("shop_core_a.logic.py", "shop_core_b4.logic.py", "shop_trial_price2.logic.py",
                                          "shop_understand3.logic.py", "shop_clearance2.logic.py"))
assert h(tp2).startswith("5dab5434") and h(clr2).startswith("80d71368")


def rep(s, old, new):
    assert s.count(old) == 1, old[:70]
    return s.replace(old, new)


tp3 = rep(tp2, "  floor=up(100*(1+c+f['fee_flat']+up(c*f['holding_bp_per_hour']*age,36000000)),100-f['fee_pct']-f['refund_risk_pct']);lo=max(floor,base);hi=min(r,max(lo,r*pct//100))\n",
          "  floor=up(100*(1+c+f['fee_flat']),100-f['fee_pct']-f['refund_risk_pct']);lo=max(floor,base);hi=min(r,max(lo,r*pct//100))\n")
wr("shop_trial_price3.logic.py", tp3)
pline = [x for x in rd("shop_trial_price2.test.py").splitlines() if x.startswith(" T=")][0]
test = ("from pathlib import Path\n"
        "def test(run,kit):\n"
        " g=run.__globals__;mine=g['bounds']\n"
        " exec(compile(Path('tools/shop_trial_price2/logic.py').read_bytes(),'<shop_trial_price2>','exec'),g);old=g['bounds'];g['bounds']=mine\n"
        + pline + "\n"
        " U=lambda s,r,c,h:dict(sku=s,list_price=r,cost=c,supplied_at=T-h*3600);up=lambda x,y:(x+y-1)//y\n"
        " M=[('G0667d440',347850,219860),('G4e4eabdb',649000,444177),('G84e88e11',767250,438080),('G59e3e5ff',195010,116654)]\n"
        " for h in (1,5,23):\n"
        "  for s,r,c in M:assert mine(U(s,r,c,h),P,T)==old(U(s,r,c,h),P,T),(s,h)\n"
        " for h in (25,41,113):\n"
        "  for s,r,c in M:\n"
        "   lo=up(100*(1+c+210),96);pct=80 if h>=40 else 90;assert mine(U(s,r,c,h),P,T)==(lo,min(r,max(lo,r*pct//100))),(s,h)\n"
        "  for u in (U('G9c9f8f94',599000,429323,h),U('G9718023b',2699000,1681498,h)):assert mine(u,P,T)==old(u,P,T),(u,h)\n"
        " assert old(U('G84e88e11',767250,498405,113),P,T) is None and mine(U('G84e88e11',767250,498405,113),P,T)==(519392,613800)\n"
        " return True\n")
wr("shop_trial_price3.test.py", test)
pm = rd("shop_trial_price2.permission.yml").replace("name: shop_trial_price2", "name: shop_trial_price3")
pm = pm.replace(". 직접 부르지 않는다.", ". (주인 쪽 v19.4: 주력 4종도 쌓인 보관비를 하한에서 뺌). 직접 부르지 않는다.")
wr("shop_trial_price3.permission.yml", pm)
compile(a + b4 + tp3 + und + clr2, "v194", "exec")

loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{h(a)}'),('shop_core_b4','{h(b4)}'),('shop_trial_price3','{h(tp3)}'),('shop_understand3','{h(und)}'),('shop_clearance2','{h(clr2)}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
cur = rd("shop_response.logic.py")
if h(cur).startswith("2536c353"):
    wr("shop_response_v193loader.logic.py", cur)      # rollback to v19.3
wr("shop_response.logic.py", loader)
for f in ("shop_trial_price3.logic.py", "shop_trial_price3.test.py", "shop_trial_price3.permission.yml", "shop_response.logic.py",
          "shop_response_v193loader.logic.py"):
    print(f, len(rd(f)), h(rd(f))[:8])
