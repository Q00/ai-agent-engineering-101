"""v19.7 and forum v7.1 (the user's call 12/7, "둘 다 진행"): a second C-grade step and fewer slow items.

1. C grade, second step: 24 hours after a unit fell to C (an A unit falls to C 96 h after supply), the first offer goes from
   50% to 30% of list and the haggling floor from 40% to 25%. Units that were C already before the 50% price went live
   (12/7 14:03:25, when shop_response v28 = v19.6 was ready) count their 24 hours from then, so they step down at 12/8 14:03.
   Storage is 12% of cost a day, so a C dryer (cost about 50만) costs about 6만 a day to keep; 30% of list (about 23만)
   beats four or five more days on the shelf.
   New names (shop_cgrade2, shop_pub_a2) so that a rollback is one loader: the v19.6 loader and the v7 forum loader still
   find shop_cgrade and shop_pub_a as they are.
2. Targets (policy, no code): the dryer 2 -> 1 and the 40-inch TV out of restock_targets; both sold one unit in seven days
   and their units aged into C. Written in spec.md, done by the agent with its policy tool.
Run: python make_v197.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")
a, b4, tp3, und, clr2, tune, cg1 = (rd(n) for n in ("shop_core_a.logic.py", "shop_core_b4.logic.py", "shop_trial_price3.logic.py",
                                                     "shop_understand3.logic.py", "shop_clearance2.logic.py", "shop_tune.logic.py",
                                                     "shop_cgrade.logic.py"))
pa1, pb, ld7 = rd("shop_pub_a.logic.py"), rd("shop_pub_b.logic.py"), rd("shop_publicity.v7split.logic.py")
assert h(cg1).startswith("367d1476") and h(pa1).startswith("fcbaa615") and h(pb).startswith("dde88cb3") and h(ld7).startswith("a482179d")
FROM = 1796619805          # 12/7 14:03:25 KST, shop_response v28 (v19.6) ready


def rep(s, old, new):
    assert s.count(old) == 1, old[:70]
    return s.replace(old, new)


cg = rep(cg1, "C_PCT=(40,50)\n", f"C_PCT=(40,50);C_LATE=(25,30);C_FROM={FROM}\n")
cg = rep(cg, "def c_bounds(u,p,t):\n", "def c_pct(u,t):return C_LATE if t-max(u['supplied_at']+345600,C_FROM)>=86400 else C_PCT\ndef c_bounds(u,p,t):\n")
cg = rep(cg, " if v and u.get('grade')=='C':r=u['list_price'];return (r*C_PCT[0]+99)//100,r*C_PCT[1]//100\n",
         " if v and u.get('grade')=='C':r=u['list_price'];lo,hi=c_pct(u,t);return (r*lo+99)//100,r*hi//100\n")
wr("shop_cgrade2.logic.py", cg)
wr("shop_cgrade2.test.py",
   "def test(run,kit):\n"
   " g=run.__globals__;cb,cc=g['c_bounds'],g['c_core'];F=g['C_FROM']\n"
   " g['_prev_bounds3']=lambda u,p,t:(519392,613800)\n"
   " u=dict(sku='G84e88e11',list_price=767250,cost=498405,grade='C',supplied_at=F-200*3600)\n"
   " assert cb(u,None,F+3600)==(306900,383625) and cb(u,None,F+86399)==(306900,383625) and cb(u,None,F+86400)==(191813,230175)\n"
   " n=dict(u,supplied_at=F+86400)\n"
   " assert cb(n,None,F+86400+119*3600)==(306900,383625) and cb(n,None,F+86400+120*3600)==(191813,230175)\n"
   " assert cb(dict(u,grade='B'),None,F+86400)==(519392,613800) and cb(dict(u,grade='A'),None,F+86400)==(519392,613800)\n"
   " g['_prev_bounds3']=lambda u,p,t:None\n"
   " assert cb(u,None,F) is None\n"
   " g['_prev_core2']=lambda a,k:a\n"
   " r=cc(dict(reply='삼성 건조기 / 현재 C등급 / 230,175원 / 72시간 보증 포함',state='input_required'),None)\n"
   " assert r['reply'].endswith('\\n'+g['CNOTE']) and r['state']=='input_required' and cc(dict(r),None)['reply'].count(g['CNOTE'])==1\n"
   " assert cc(dict(reply='현재 A등급'),None)=={'reply':'현재 A등급'} and cc('x',None)=='x'\n"
   " assert run({},kit)['ok'] is False\n"
   " return True\n")
pm = rd("shop_cgrade.permission.yml").replace("name: shop_cgrade", "name: shop_cgrade2")
pm = pm.split("description: ")[0] + ("description: 라이브러리. shop_response가 지문을 확인하고 불러 쓰는 C등급 정리 값(주인 쪽 v19.7: C등급이 된 뒤 24시간은 "
                                     "첫 제시 정가 50%·바닥 40%, 그 뒤 30%·25%, 답에 C등급인 까닭·고장 가능성·72시간 전액 환불). 직접 부르지 않는다.\n") + "permission:" + pm.split("permission:")[1]
wr("shop_cgrade2.permission.yml", pm)
compile(a + b4 + tp3 + und + clr2 + tune + cg, "v197", "exec")
loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{h(a)}'),('shop_core_b4','{h(b4)}'),('shop_trial_price3','{h(tp3)}'),('shop_understand3','{h(und)}'),('shop_clearance2','{h(clr2)}'),('shop_tune','{h(tune)}'),('shop_cgrade2','{h(cg)}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
cur = rd("shop_response.logic.py")
if h(cur).startswith("22e310ca"):
    wr("shop_response_v196loader.logic.py", cur)      # rollback to v19.6
assert h(rd("shop_response_v196loader.logic.py")).startswith("22e310ca")
wr("shop_response.logic.py", loader)

pa = rep(pa1, " if u.get('grade')=='C':return r*50//100\n", f" if u.get('grade')=='C':return r*(30 if t-max(at+345600,{FROM})>=86400 else 50)//100\n")
wr("shop_pub_a2.logic.py", pa)
wr("shop_pub_a2.test.py", "def test(run,kit):\n g=run.__globals__;p={'fixed':{},'adjustable':{}};F=" + str(FROM) + "\n"
   " u=dict(sku='G84e88e11',list_price=767250,cost=498405,supplied_at=F-200*3600,grade='C')\n"
   " assert g['first_price'](u,p,F+3600)==383625 and g['first_price'](u,p,F+86400)==230175\n"
   " assert g['first_price'](dict(u,supplied_at=F+86400),p,F+86400+100*3600)==383625\n"
   " assert g['card']()['name']==g['NAME'] and g['CAP']=={'G4e4eabdb':558140}\n"
   " return run({},kit)['ok'] is False\n")
pm = rd("shop_pub_a.permission.yml").replace("name: shop_pub_a", "name: shop_pub_a2").replace("C등급은 정가 50%", "C등급은 정가 50%, 24시간 뒤 30%")
wr("shop_pub_a2.permission.yml", pm)
ld = rep(ld7, f"('shop_pub_a','{h(pa1)}')", f"('shop_pub_a2','{h(pa)}')")
wr("shop_publicity_v7loader.logic.py", ld7)           # rollback to forum v7 (12/7 14:35)
wr("shop_publicity.v71.logic.py", ld)
wr("shop_publicity.logic.py", ld)
st = rd("shop_publicity.test.py")
assert h(st).startswith("9652f52d")
st = rep(st, " assert first_price(c,p,t)==383625 and first_price(dict(c,grade='B'),p,t)==613800\n",
         " assert first_price(c,p,t)==383625 and first_price(dict(c,grade='B'),p,t)==613800\n"
         f" assert first_price(c,p,{FROM}+86400)==230175\n")
wr("shop_publicity.v71s.test.py", st)
wr("shop_publicity.test.py", st)
ft = rep(rd("shop_publicity.v7cfull.test.py"), " assert first_price(c,p,t)==383625 and first_price(dict(c,grade='B'),p,t)==613800\n",
         " assert first_price(c,p,t)==383625 and first_price(dict(c,grade='B'),p,t)==613800\n"
         f" assert first_price(c,p,{FROM}+86400)==230175\n")
wr("shop_publicity.v71full.test.py", ft)
compile(pa, "pa2", "exec"); compile(ld, "ld71", "exec")
for f in ("shop_cgrade2.logic.py", "shop_cgrade2.test.py", "shop_cgrade2.permission.yml", "shop_response.logic.py", "shop_response_v196loader.logic.py",
          "shop_pub_a2.logic.py", "shop_pub_a2.test.py", "shop_pub_a2.permission.yml", "shop_publicity.logic.py", "shop_publicity_v7loader.logic.py",
          "shop_publicity.test.py", "shop_publicity.v71full.test.py"):
    s = rd(f); print(f, len(s), len(s.encode()), h(s)[:8])
print("full shop_cgrade2:", h(cg)); print("full shop_pub_a2:", h(pa))
