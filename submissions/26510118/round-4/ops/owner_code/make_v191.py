"""v19.1: a trial item's first offer is at most 105% of its policy expected_price (the user's call 11/29 18:00: sell
the PC faster, still at a profit). Items whose expected_price is already 90% of list (TV, chair, sofa) keep their
price; only the PC changes, with its expected_price lowered to 1,890,000 in policy (first offer 1,984,500, haggle floor
1,890,000). The same line goes into the forum tool so the forum shows the same price.
Also shop_understand v3: when the only matching unit is held by this claimed name's checkout from another context
(the buyer sends each message as a new context), the reply says that checkout is still valid for N minutes and a new
one comes after that, instead of "no stock" (18:02 엄대환-a11d got "no stock" 15 s after his PC checkout and posted a
warning on the forum). The checkout itself is still not handed to another context (the agent's 14:44 objection).
The new libraries get new names (shop_trial_price2, shop_understand3) so the v19 and v18.3 loaders stay valid for a
rollback (they check the hashes of shop_trial_price and shop_understand, which stay registered).
Run: python make_v191.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
a, b4, tp, und, pub = (rd(n) for n in ("shop_core_a.logic.py", "shop_core_b4.logic.py", "shop_trial_price.logic.py",
                                        "shop_understand3.logic.py", "shop_publicity.v4.logic.py"))
assert h(a).startswith("0eb031e2") and h(b4).startswith("c57b4588") and h(tp).startswith("c44c6d58")
assert h(pub).startswith("6da1a91d")


def rep(s, old, new, cnt=1):
    assert s.count(old) == cnt, (old[:70], s.count(old))
    return s.replace(old, new)


old = "  lo=max(floor,min(base,e) if type(e) is int and e>0 else base);hi=min(r,max(lo,r*min(pct,TRIAL_PCT)//100))\n"
tp2 = rep(tp, old, old + "  if type(e) is int and e>0:hi=max(lo,min(hi,e*105//100))\n")
(HERE / "shop_trial_price2.logic.py").write_text(tp2, encoding="utf-8", newline="\n")
oldp = "  lo=max(floor,min(base,e) if type(e) is int and e>0 else base);hi=min(r,max(lo,r*min(pct,90)//100))\n"
pub5 = rep(pub, oldp, oldp + "  if type(e) is int and e>0:hi=max(lo,min(hi,e*105//100))\n")
(HERE / "shop_publicity.v5.logic.py").write_text(pub5, encoding="utf-8", newline="\n")
compile(a + b4 + tp2 + und, "v191", "exec")

t = rd("shop_trial_price.test.py")
t = rep(t, "'restock_targets':{'G9718023b':{'target':1,'expected_price':1949700}",
        "'restock_targets':{'G9718023b':{'target':1,'expected_price':1890000},'G9c9f8f94':{'target':1,'expected_price':539100}")
t = rep(t, " assert mine(U('G9718023b',2699000,1681498,5),P,T)==(1949700,2429100)\n",
        " assert mine(U('G9718023b',2699000,1681498,5),P,T)==(1890000,1984500)\n")
t = rep(t, " lo,hi=mine(U('G9718023b',2699000,1681498,30),P,T);assert lo==-(-100*(1+1681498+210)//96) and hi==2429100\n",
        " lo,hi=mine(U('G9718023b',2699000,1681498,30),P,T);assert lo==-(-100*(1+1681498+210)//96) and hi==1984500\n")
(HERE / "shop_trial_price2.test.py").write_text(t, encoding="utf-8", newline="\n")
pt = rd("shop_publicity.v4.test.py")
pt = rep(pt, " assert first_price(dict(u,sku='G9c9f8f94',list_price=599000,cost=429323),p,t)==539100",
         " p2=dict(p,adjustable=dict(p['adjustable'],restock_targets={'G9718023b':{'target':1,'expected_price':1890000}}))\n"
         " assert first_price(dict(u,sku='G9718023b',list_price=2699000,cost=1681498),p2,t)==1984500\n"
         " assert first_price(dict(u,sku='G9c9f8f94',list_price=599000,cost=429323),p,t)==539100")
(HERE / "shop_publicity.v5.test.py").write_text(pt, encoding="utf-8", newline="\n")

loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{h(a)}'),('shop_core_b4','{h(b4)}'),('shop_trial_price2','{h(tp2)}'),('shop_understand3','{h(und)}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
cur = rd("shop_response.logic.py")
if h(cur).startswith("a2669737"):
    (HERE / "shop_response_v19loader.logic.py").write_text(cur, encoding="utf-8", newline="\n")      # rollback to v19
(HERE / "shop_response.logic.py").write_text(loader, encoding="utf-8", newline="\n")
for f in ("shop_trial_price2.logic.py", "shop_trial_price2.test.py", "shop_understand3.logic.py", "shop_publicity.v5.logic.py", "shop_publicity.v5.test.py", "shop_response.logic.py"):
    print(f, len(rd(f)), h(rd(f))[:8])

und_t = rd("shop_understand.test.py")
(HERE / "shop_understand3.test.py").write_text(und_t, encoding="utf-8", newline="\n")
for n, src, desc in (("shop_trial_price2", "shop_trial_price.permission.yml", "(주인 쪽 v19.1: 시험 품목 첫 제시는 예상가의 105% 이하)"),
                     ("shop_understand3", "shop_understand.permission.yml", "(주인 쪽 v19.1: 자기 이름의 다른 대화 결제서가 유효하면 재고 없음 대신 남은 시간 안내)")):
    pm = rd(src).replace("name: " + src.split(".")[0], "name: " + n)
    pm = pm.replace("직접 부르지 않는다.", desc + ". 직접 부르지 않는다.")
    (HERE / (n + ".permission.yml")).write_text(pm, encoding="utf-8", newline="\n")
    print(n, "permission", h(pm)[:8])
