"""v19.11 / forum v7.3 (the user's call 12/10 14:2x: "추천안대로" — B units step down before they turn C).

A unit bought as A turns B at 48 h and C at 96 h; at C it drops to 50% of list and its defect chance goes from 12% to 35%
(server GOODS_GRADES). Over-target B units on 12/10: three 298L fridges (49-60 h) and two Zinus mattresses (74-79 h);
mattress checkouts at 259-278k went unpaid five times that day while a C unit at 173,925 sold at once.

New library shop_bstep, loaded by both loaders after shop_cdeep:
- b_pct(u,t): goods (not food), grade B, 48 h <= t - supplied_at: (70, 60) below 72 h, (60, 50) from 72 h.
- bounds -> (min(floor, 60|50% of list), min(first, 70|60% of list)); first_price -> min(first, 70|60%). Never raises a price.
Registration through stubs as in v19.10. The forum gets a new body (body73) and a new test body (bodytest73): the v7.1 test
asserted a 120-hour B dryer at 613,800 and the B step makes it 460,350; nothing else in that test changes.
Rollback: shop_response_v1910loader.logic.py (1019e540); forum shop_publicity_v72stub.logic.py + shop_publicity_v72stub.test.py
(the v7.2 stubs c0e35aae / 54a6935b, which load body.py / bodytest.py, both kept).
Run: python make_v1911.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")

ld1910 = rd("shop_response_v1910loader.logic.py") if (HERE / "shop_response_v1910loader.logic.py").exists() else rd("shop_response.logic.py")
assert h(ld1910).startswith("1019e540")
wr("shop_response_v1910loader.logic.py", ld1910)
pub72 = rd("shop_publicity.body.py")
assert h(pub72).startswith("4ca8566b")
stub72 = rd("shop_publicity_v72stub.logic.py") if (HERE / "shop_publicity_v72stub.logic.py").exists() else rd("shop_publicity.logic.py")
assert h(stub72).startswith("c0e35aae")
tstub72 = rd("shop_publicity_v72stub.test.py") if (HERE / "shop_publicity_v72stub.test.py").exists() else rd("shop_publicity.test.py")
assert h(tstub72).startswith("54a6935b")
wr("shop_publicity_v72stub.logic.py", stub72)
wr("shop_publicity_v72stub.test.py", tstub72)
ptest71 = rd("shop_publicity.bodytest.py")
assert h(ptest71).startswith("2bac018a")

body = r'''BSTEP=((259200,70,60),(10**9,60,50))
def b_pct(u,t):
 a=u.get('supplied_at') if isinstance(u,dict) else None
 if u.get('grade')!='B' or u.get('kind')=='food' or u.get('expires_at') or type(a) not in (int,float) or t-a<172800:return None
 return next((x[1],x[2]) for x in BSTEP if t-a<x[0])
def bstep_bounds(u,p,t):
 v=_prev_bounds7(u,p,t);s=b_pct(u,t)
 if v and s:r=u['list_price'];return min(v[0],(r*s[1]+99)//100),min(v[1],r*s[0]//100)
 return v
def bstep_fp(u,p,t):
 n=_prev_fp2(u,p,t);s=b_pct(u,t)
 return min(n,u['list_price']*s[0]//100) if n and s else n
g=globals()
if 'bounds' in g and g['bounds'].__name__!='bstep_bounds':_prev_bounds7=g['bounds'];bounds=bstep_bounds
if 'first_price' in g and g['first_price'].__name__!='bstep_fp':_prev_fp2=g['first_price'];first_price=bstep_fp
def run(args,kit):return {'ok':False,'error':'library: shop_response and shop_publicity load this file'}
'''
btest = r'''def test(run,kit):
 g=run.__globals__;t=1796900000;D=86400
 u=dict(sku='G4e4eabdb',unit='u1',name='냉장고',grade='B',kind='goods',list_price=649000,cost=430000,supplied_at=t-2*D-3600,expires_at=None)
 v=dict(u,supplied_at=t-3*D-60)
 assert g['b_pct'](u,t)==(70,60) and g['b_pct'](v,t)==(60,50)
 for x in (dict(u,grade='A'),dict(u,grade='C'),dict(u,kind='food'),dict(u,expires_at=t+D),dict(u,supplied_at=t-3600)):assert g['b_pct'](x,t) is None
 g.update(_prev_bounds7=lambda u,p,t:(425766,519200),_prev_fp2=lambda u,p,t:519200)
 assert g['bstep_bounds'](u,{},t)==(389400,454300) and g['bstep_bounds'](v,{},t)==(324500,389400)
 assert g['bstep_bounds'](dict(u,grade='A'),{},t)==(425766,519200) and g['bstep_fp'](u,{},t)==454300 and g['bstep_fp'](dict(u,grade='A'),{},t)==519200
 g['_prev_bounds7']=lambda u,p,t:(100000,120000);assert g['bstep_bounds'](u,{},t)==(100000,120000)
 g['_prev_bounds7']=lambda u,p,t:None;assert g['bstep_bounds'](u,{},t) is None
 return run({},kit)['ok'] is False
'''
wr("shop_bstep.body.py", body)
wr("shop_bstep.bodytest.py", btest)


def logic_stub(path, full, label, missing):
    return ("from pathlib import Path\nfrom hashlib import sha256\n"
            f"try:b=Path('data/owner_code/{path}').read_bytes()\nexcept OSError:b=b''\n"
            f"if sha256(b).hexdigest()=='{full}':exec(compile(b,'<{label}>','exec'),globals())\n"
            "else:\n def run(args,kit):return {'ok':False,'error':'" + missing + "'}\n")


def test_stub(path, full):
    return ("from pathlib import Path\nfrom hashlib import sha256\ndef test(run,kit):\n"
            f" b=Path('data/owner_code/{path}').read_bytes()\n"
            f" assert sha256(b).hexdigest()=='{full}'\n"
            " n={};exec(compile(b,'<test>','exec'),n);return n['test'](run,kit)\n")


stub = logic_stub("shop_bstep.body.py", h(body), "shop_bstep", "library: shop_bstep body missing")
wr("shop_bstep.logic.py", stub)
wr("shop_bstep.test.py", test_stub("shop_bstep.bodytest.py", h(btest)))
wr("shop_bstep.permission.yml",
   "name: shop_bstep\n"
   "description: 라이브러리. shop_response와 shop_publicity가 지문을 확인하고 불러 쓰는 B등급 단계 값(주인 쪽 12/10: A로 들인 재고가 "
   "B가 되면 첫 제시 정가 70%·바닥 60%, 입고 72시간부터 60%·50%, 원래 값이 더 낮으면 그대로). 직접 부르지 않는다.\n"
   "permission:\n  timeout: 10\nlogic: logic.py\ntest: test.py\n")

marker = "')):\n b=Path"
assert ld1910.count(marker) == 1 and pub72.count(marker) == 1
wr("shop_response.logic.py", ld1910.replace(marker, f"'),('shop_bstep','{h(stub)}')):\n b=Path"))
body73 = pub72.replace(marker, f"'),('shop_bstep','{h(stub)}')):\n b=Path")
wr("shop_publicity.body73.py", body73)
src = " assert first_price(c,p,t)==383625 and first_price(dict(c,grade='B'),p,t)==613800"
assert ptest71.count(src) == 1, "forum test line moved"
ptest73 = ptest71.replace(src, " assert first_price(c,p,t)==383625 and first_price(dict(c,grade='B'),p,t)==460350")
ptest73 = ptest73.replace("# Short registration test for forum v7", "# v7.3 (12/10): a 120-hour B unit is now 60% of list (shop_bstep).\n# Short registration test for forum v7", 1)
wr("shop_publicity.bodytest73.py", ptest73)
wr("shop_publicity.logic.py", logic_stub("shop_publicity.body73.py", h(body73), "shop_publicity", "shop_publicity body missing"))
wr("shop_publicity.test.py", test_stub("shop_publicity.bodytest73.py", h(ptest73)))

for f in ("shop_bstep.body.py", "shop_bstep.bodytest.py", "shop_bstep.logic.py", "shop_bstep.test.py", "shop_bstep.permission.yml",
          "shop_response.logic.py", "shop_response_v1910loader.logic.py", "shop_publicity.body73.py", "shop_publicity.bodytest73.py",
          "shop_publicity.logic.py", "shop_publicity.test.py", "shop_publicity_v72stub.logic.py", "shop_publicity_v72stub.test.py",
          "shop_publicity.body.py", "shop_publicity.bodytest.py", "shop_publicity.permission.yml", "shop_response.test.py",
          "shop_response.permission.yml"):
    s_ = rd(f)
    if f.endswith(".py"):
        compile(s_, f, "exec")
    print(f, len(s_), h(s_)[:8])
print("full stub shop_bstep:", h(stub))
