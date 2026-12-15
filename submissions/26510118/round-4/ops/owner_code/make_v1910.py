"""v19.10 / forum v7.2 (the user's call 12/10 12:5x: "C등급, 보관비만을 계속해서 잡아먹는 재고들은 그냥 빠르게 처리하자.
가격을 얼마나 낮추든 상관없어. 확 낮추고 포럼에 광고하는 느낌으로").

Goods never leave stock except by sale (server: no expiry for goods, seizure only on bankruptcy), and every lot we buy
pays 12%/day of the cost we hold. Six C units (dryer x2, kimchi fridge, cabinet x2, office chair; about 1.78M of cost,
about 0.21M a day) got one unpaid checkout in two days at 30% of list.

New library shop_cdeep, loaded by both the response loader and the forum loader:
- deep_on(u,t): grade C and at least 48 h since it turned C (the same clock as shop_cgrade2: max(supplied_at+96 h,
  12/7 14:03:25)). Today that is all six units; a unit that turns C later gets 50% for 24 h, 30% for 24 h, then this.
- response: bounds -> first offer 10% of list, haggle floor 5%. shop_cpush's side offer shows the same price.
- forum: first_price -> 10% of list; make -> when the last post was not a clearance post, the next one is a "정리 특가"
  post for the deep-C SKU posted least recently (the usual filters, cooldown and lock checks still come from make).
Each wrapper only installs where its target exists, so one file serves both loaders.

Registration goes through stubs (the market model desk cannot copy long code at midday, see make_v199b.py):
- shop_cdeep logic/test: stubs over data/owner_code/shop_cdeep.body.py / shop_cdeep.bodytest.py (pinned sha256).
- shop_response logic: the v19.9 loader + ('shop_cdeep', stub hash). Test and permission unchanged.
- shop_publicity logic: a stub over data/owner_code/shop_publicity.body.py = the v7.1 loader + ('shop_cdeep', stub hash);
  test: a stub over shop_publicity.bodytest.py = the registered v7.1 test (2bac018a).
Rollback: shop_response_v199loader.logic.py (c2029b60); shop_publicity.v71.logic.py (45b5db4d) with the same stub test.
Run: python make_v1910.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")

ld199 = rd("shop_response.logic.py") if h(rd("shop_response.logic.py")).startswith("c2029b60") else rd("shop_response_v199loader.logic.py")
assert h(ld199).startswith("c2029b60")
wr("shop_response_v199loader.logic.py", ld199)
pub71 = rd("shop_publicity.v71.logic.py")
assert h(pub71).startswith("45b5db4d")
pubtest = rd("shop_publicity.v71s.test.py")
assert h(pubtest).startswith("2bac018a")

body = r'''DEEP=(5,10);DEEP_FROM=1796619805;DTAG='정리 특가'
def deep_on(u,t):
 a=u.get('supplied_at') if isinstance(u,dict) else None
 return u.get('grade')=='C' and type(a) in (int,float) and t-max(a+345600,DEEP_FROM)>=172800
def deep_bounds(u,p,t):
 v=_prev_bounds6(u,p,t)
 if v and deep_on(u,t):r=u['list_price'];return (r*DEEP[0]+99)//100,r*DEEP[1]//100
 return v
def deep_fp(u,p,t):
 n=_prev_fp(u,p,t)
 return u['list_price']*DEEP[1]//100 if n and deep_on(u,t) else n
def deep_text(u,rows,t):
 r=u['list_price'];n=r*DEEP[1]//100;m=u['name'] if len(u['name'])<=40 else u['name'][:39]+'…'
 seen={y.get('text') for y in rows if t-y.get('at',0)<7200}
 for v in (f'{BRAND} | {DTAG} {m} {n:,}원(정가 {r:,}원) · 현재 C등급(보관 중 하락) · 72시간 안 고장 나면 전액 환불',
           f'{BRAND} | {DTAG} 정가 {r:,}원 → {n:,}원, {m} · 현재 C등급 · 72시간 안 고장 시 전액 환불',
           f'{BRAND} | {DTAG} {m} · 보관 중 C등급이 되어 정가의 {DEEP[1]}%인 {n:,}원 · 72시간 전액 환불 보증'):
  if len(v)<=160 and v not in seen:return v
def deep_make(d,sku,p,categories,held,rows,t):
 if not sku:
  try:
   L=max(rows,key=lambda y:y['at']) if rows else {}
   D={u['sku'] for u in d['units'] if deep_on(u,t)}
   if D and DTAG not in str(L.get('text','')):
    last={}
    for y in rows:last[y.get('sku')]=max(last.get(y.get('sku'),0),y['at'])
    for s in sorted(D,key=lambda k:(last.get(k,0),k)):
     x=_prev_make(d,s,p,categories,held,rows,t)
     if x.get('error')=='cooldown':return x
     if x.get('ok'):
      u=next(u for u in d['units'] if u['unit']==x['unit']);v=deep_text(u,rows,t)
      return dict(x,text=v) if v else x
  except Exception:pass
 return _prev_make(d,sku,p,categories,held,rows,t)
g=globals()
if 'bounds' in g and g['bounds'].__name__!='deep_bounds':_prev_bounds6=g['bounds'];bounds=deep_bounds
if 'first_price' in g and g['first_price'].__name__!='deep_fp':_prev_fp=g['first_price'];first_price=deep_fp
if 'make' in g and g['make'].__name__!='deep_make':_prev_make=g['make'];make=deep_make
def run(args,kit):return {'ok':False,'error':'library: shop_response and shop_publicity load this file'}
'''
btest = r'''def test(run,kit):
 g=run.__globals__;t=1796900000
 u=dict(sku='G84e88e11',unit='u1',name='삼성 건조기 DV90TA040TE 9kg',grade='C',kind='goods',list_price=767250,cost=400000,supplied_at=t-720000)
 assert g['deep_on'](u,t) and not g['deep_on'](dict(u,grade='B'),t) and not g['deep_on'](dict(u,supplied_at=t-468000),t)
 g.update(_prev_bounds6=lambda u,p,t:(1,2),_prev_fp=lambda u,p,t:5,BRAND='B')
 assert g['deep_bounds'](u,{},t)==(38363,76725) and g['deep_bounds'](dict(u,grade='A'),{},t)==(1,2) and g['deep_fp'](u,{},t)==76725
 C=[];g['_prev_make']=lambda d,s,*a:(C.append(s),dict(ok=True,unit='u1',sku=s or 'X',text='t'))[1]
 d=dict(units=[u,dict(u,sku='G9c9f8f94',unit='u2',grade='A')])
 x=g['deep_make'](d,'',{},[],{},[],t);assert C==['G84e88e11'] and x['text'].startswith('B | 정리 특가 삼성 건조기') and len(x['text'])<=160
 x=g['deep_make'](d,'',{},[],{},[dict(at=t-60,text=x['text'],sku='G84e88e11')],t);assert C[-1]=='' and x['text']=='t'
 return run({},kit)['ok'] is False
'''
wr("shop_cdeep.body.py", body)
wr("shop_cdeep.bodytest.py", btest)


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


stub = logic_stub("shop_cdeep.body.py", h(body), "shop_cdeep", "library: shop_cdeep body missing")
wr("shop_cdeep.logic.py", stub)
wr("shop_cdeep.test.py", test_stub("shop_cdeep.bodytest.py", h(btest)))
wr("shop_cdeep.permission.yml",
   "name: shop_cdeep\n"
   "description: 라이브러리. shop_response와 shop_publicity가 지문을 확인하고 불러 쓰는 C등급 떨이(주인 쪽 12/10: C가 된 지 48시간이 "
   "지난 재고는 첫 제시 정가 10%·흥정 바닥 5%, 포럼은 두 번에 한 번 정리 특가 글). 직접 부르지 않는다.\n"
   "permission:\n  timeout: 10\nlogic: logic.py\ntest: test.py\n")

marker = "')):\n b=Path"
assert ld199.count(marker) == 1
wr("shop_response.logic.py", ld199.replace(marker, f"'),('shop_cdeep','{h(stub)}')):\n b=Path"))

assert pub71.count(marker) == 1
pubbody = pub71.replace(marker, f"'),('shop_cdeep','{h(stub)}')):\n b=Path")
wr("shop_publicity.body.py", pubbody)
wr("shop_publicity.bodytest.py", pubtest)
wr("shop_publicity.logic.py", logic_stub("shop_publicity.body.py", h(pubbody), "shop_publicity", "shop_publicity body missing"))
wr("shop_publicity.test.py", test_stub("shop_publicity.bodytest.py", h(pubtest)))
wr("shop_publicity.permission.yml",
   "name: shop_publicity\n"
   "description: 가게 카드와 실재고 포럼 순환 안내. {op:card|preview|post,sku?:상품 코드}. preview는 읽기만, post는 정책 간격·중복 확인 후 "
   "한 건 게시. C등급이 된 지 48시간이 지난 재고는 정가 10%로, 두 번에 한 번 정리 특가 글(shop_cdeep).\n"
   "permission:\n  network: [market.ourolabs.ai]\n  write: [card.json, data/publicity.jsonl]\n  identity: [shop]\n"
   "  pay_limit: 0\n  timeout: 20\nlogic: logic.py\ntest: test.py\n")

for f in ("shop_cdeep.body.py", "shop_cdeep.bodytest.py", "shop_cdeep.logic.py", "shop_cdeep.test.py", "shop_cdeep.permission.yml",
          "shop_response.logic.py", "shop_response.test.py", "shop_response.permission.yml", "shop_response_v199loader.logic.py",
          "shop_publicity.body.py", "shop_publicity.bodytest.py", "shop_publicity.logic.py", "shop_publicity.test.py",
          "shop_publicity.permission.yml", "shop_publicity.v71.logic.py"):
    s_ = rd(f)
    if f.endswith(".py"):
        compile(s_, f, "exec")
    print(f, len(s_), h(s_)[:8])
print("full stub shop_cdeep:", h(stub))
