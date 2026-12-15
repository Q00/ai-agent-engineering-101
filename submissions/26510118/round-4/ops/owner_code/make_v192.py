"""v19.2: clear the PC at 1,600,000 (the user's call 11/30 14:40). Customers said their wallets hold about 1.6M, and the
haggle floor (cost + fee + 3%, about 1,751,800) kept the price at 1,800,000. A small library shop_clearance wraps
`bounds` so that this one unit (SKU G9718023b with cost 1,681,498) has first offer = floor = 1,600,000; every other unit
keeps the old bounds. The key includes the cost, so a PC bought later at another cost is not affected. The forum tool v6
gets the same table so the forum shows the same price. The loader adds shop_clearance after shop_understand3; the v19.1
loader is kept for a rollback.
Run: python make_v192.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")
a, b4, tp2, und, pub = (rd(n) for n in ("shop_core_a.logic.py", "shop_core_b4.logic.py", "shop_trial_price2.logic.py",
                                         "shop_understand3.logic.py", "shop_publicity.v5.logic.py"))
assert h(a).startswith("0eb031e2") and h(b4).startswith("c57b4588") and h(tp2).startswith("5dab5434")
assert h(und).startswith("d4f3ca16")


def rep(s, old, new, cnt=1):
    assert s.count(old) == cnt, (old[:70], s.count(old))
    return s.replace(old, new)


clr = ("CLEAR={('G9718023b',1681498):1600000}\n"
       "if getattr(globals().get('bounds'),'__name__','')!='clear_bounds':_prev_bounds=globals().get('bounds')\n"
       "def clear_bounds(u,p,t):\n"
       " v=_prev_bounds(u,p,t) if _prev_bounds else None\n"
       " x=CLEAR.get((u.get('sku'),u.get('cost')))\n"
       " if x and v and x<=u.get('list_price',0):return x,x\n"
       " return v\n"
       "bounds=clear_bounds\n"
       "def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}\n")
wr("shop_clearance.logic.py", clr)

tpt = rd("shop_trial_price2.test.py")
pline = [x for x in tpt.splitlines() if x.startswith(" T=")]
assert len(pline) == 1
pline = rep(pline[0], "'G9718023b':{'target':1,'expected_price':1890000}", "'G9718023b':{'target':1,'expected_price':1714286}")
ct = ("from pathlib import Path\n"
      "def test(run,kit):\n"
      " g=run.__globals__;mine=g['clear_bounds']\n"
      " for n in ('shop_core_a','shop_trial_price2'):exec(compile(Path('tools/'+n+'/logic.py').read_bytes(),'<'+n+'>','exec'),g)\n"
      " old=g['bounds'];g['_prev_bounds']=old;g['bounds']=mine\n"
      + pline + "\n"
      " U=lambda s,r,c,h:dict(sku=s,list_price=r,cost=c,supplied_at=T-h*3600)\n"
      " for h in (1,5,25,41,49):\n"
      "  for u in (U('G0667d440',347850,219860,h),U('G4e4eabdb',649000,444177,h),U('G84e88e11',767250,438080,h),U('G59e3e5ff',195010,116654,h),\n"
      "            U('G9c9f8f94',599000,429323,h),U('G9718023b',2699000,1700000,h)):assert mine(u,P,T)==old(u,P,T),(u,h)\n"
      "  assert mine(U('G9718023b',2699000,1681498,h),P,T)==(1600000,1600000),h\n"
      " assert old(U('G9718023b',2699000,1681498,30),P,T)[0]>1700000\n"
      " assert mine(dict(U('G9718023b',2699000,1681498,1),supplied_at=T+60),P,T) is None\n"
      " return True\n")
wr("shop_clearance.test.py", ct)
pm = rd("shop_trial_price2.permission.yml")
pm = rep(pm, "name: shop_trial_price2", "name: shop_clearance")
pm = pm.split("description: ")[0] + ("description: 라이브러리. shop_response가 지문을 확인하고 불러 쓰는 정리 값 표(주인 쪽 v19.2: "
                                     "조립 PC G9718023b 원가 1,681,498원 1대만 첫 제시·하한 1,600,000원, 다른 상품은 그대로). 직접 부르지 않는다.\n") \
     + "permission:" + pm.split("permission:")[1]
wr("shop_clearance.permission.yml", pm)

old = "MAIN=frozenset(('G4e4eabdb','G84e88e11','G0667d440','G59e3e5ff'));CATS_FIX={'컴퓨터>':'컴퓨터/비디오게임>'}\n"
pub6 = rep(pub, old, old + "CLEAR={('G9718023b',1681498):1600000}\n")
oldv = " if any(type(v)!=int for v in (r,c,at)) or not 0<c<=r or not 0<at<=t:return\n age=t-at;"
pub6 = rep(pub6, oldv, " if any(type(v)!=int for v in (r,c,at)) or not 0<c<=r or not 0<at<=t:return\n"
                       " x=CLEAR.get((u.get('sku'),c))\n if x and x<=r:return x\n age=t-at;")
wr("shop_publicity.v6.logic.py", pub6)
pt = rd("shop_publicity.v5.test.py")
pt = rep(pt, "from logic import BRAND,NAME,make,card,first_price,MAIN,CATS_FIX", "from logic import BRAND,NAME,make,card,first_price,MAIN,CATS_FIX,CLEAR")
pt = rep(pt, " assert first_price(dict(u,sku='G9718023b',list_price=2699000,cost=1681498),p2,t)==1984500\n",
         " assert first_price(dict(u,sku='G9718023b',list_price=2699000,cost=1681498),p2,t)==1600000 and CLEAR=={('G9718023b',1681498):1600000}\n"
         " assert first_price(dict(u,sku='G9718023b',list_price=2699000,cost=1681499),p2,t)==1984500\n")
wr("shop_publicity.v6.test.py", pt)
compile(a + b4 + tp2 + und + clr, "v192", "exec")
compile(pub6, "pub6", "exec")

loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{h(a)}'),('shop_core_b4','{h(b4)}'),('shop_trial_price2','{h(tp2)}'),('shop_understand3','{h(und)}'),('shop_clearance','{h(clr)}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
cur = rd("shop_response.logic.py")
if h(cur).startswith("775a462b"):
    wr("shop_response_v191loader.logic.py", cur)      # rollback to v19.1
wr("shop_response.logic.py", loader)
for f in ("shop_clearance.logic.py", "shop_clearance.test.py", "shop_clearance.permission.yml", "shop_publicity.v6.logic.py",
          "shop_publicity.v6.test.py", "shop_response.logic.py", "shop_response_v191loader.logic.py"):
    print(f, len(rd(f)), h(rd(f))[:8])
