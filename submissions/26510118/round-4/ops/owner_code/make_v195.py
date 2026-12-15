"""v19.5 and forum v7 (the user's call 12/4 10:45).

1. Dining sets: the market has no dining table. Customers looking for a 식탁·의자 set were offered the office chair
   (and once a cabinet) and never paid: 25 chair checkouts from 12/1, 1 paid. shop_tune answers a message that asks
   for a dining set and names none of our products honestly ("no dining table anywhere on the market") with no
   checkout. Replayed over every past message with 식탁: 178 of 179 caught, none followed by a purchase.
2. Fridge first offer: other shops stocked about 60 of the Samsung 298L fridge and sold it at 558,140; ours opened at
   649,000. shop_tune caps that SKU's first offer at 558,140 (the floor is unchanged).
The forum tool v7 shows the same fridge price and, like v19.4, keeps holding out of the main lines' floor.
Run: python make_v195.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")
a, b4, tp3, und, clr2, pub6 = (rd(n) for n in ("shop_core_a.logic.py", "shop_core_b4.logic.py", "shop_trial_price3.logic.py",
                                                "shop_understand3.logic.py", "shop_clearance2.logic.py", "shop_publicity.v6.logic.py"))
assert h(tp3).startswith("f98c5c39") and h(clr2).startswith("80d71368") and h(pub6).startswith("a7fd0663")


def rep(s, old, new):
    assert s.count(old) == 1, old[:70]
    return s.replace(old, new)


tune = ("import re\n"
        "DINING_SET=r'식탁\\s*(?:과|와|이랑|랑|·|,|/|\\+|및|하고)?\\s*(?:식탁용?\\s*)?의자|식탁\\s*세트|식탁만|식탁을|식탁이|식탁\\s*하나'\n"
        "OUR_NAMES=r'클라우드백|t800|지누스|삼성|lg|엘지|장인가구|파로마|메가\\s*tv|캐리어|디오스|싸이킹|g[0-9a-f]{8}'\n"
        "NO_TABLE=('식탁·의자 세트: 시장 카탈로그에 식탁(테이블)과 식탁 세트가 없어 어느 가게도 팔 수 없습니다. 저희가 파는 의자는 '\n"
        "          '사무용 메쉬 의자 한 종류라 식탁 세트를 대신하지 못합니다. 다른 가전·가구가 필요하시면 품목을 따로 말씀해 주세요.')\n"
        "CAP={'G4e4eabdb':558140}\n"
        "if getattr(globals().get('bounds'),'__name__','')!='tuned_bounds':_prev_bounds2=globals().get('bounds')\n"
        "if getattr(globals().get('_core'),'__name__','')!='tuned_core':_prev_core=globals().get('_core')\n"
        "def tuned_bounds(u,p,t):\n"
        " v=_prev_bounds2(u,p,t) if _prev_bounds2 else None\n"
        " c=CAP.get(u.get('sku'))\n"
        " if v and c:return v[0],max(v[0],min(v[1],c))\n"
        " return v\n"
        "def dining_only(a):\n"
        " if not isinstance(a,dict) or not isinstance(a.get('text'),str):return False\n"
        " d=a.get('data');t=a['text'].casefold()\n"
        " if isinstance(d,dict) and d.get('sku'):return False\n"
        " return '식탁' in t and re.search(DINING_SET,t) is not None and not re.search(OUR_NAMES,t)\n"
        "def tuned_core(a,k):\n"
        " if not dining_only(a):return _prev_core(a,k)\n"
        " first=shop_intake(a)\n"
        " return first if first is not None else dict(reply=NO_TABLE,state='completed')\n"
        "bounds=tuned_bounds\n"
        "_core=tuned_core\n"
        "def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}\n")
wr("shop_tune.logic.py", tune)
pline = [x for x in rd("shop_trial_price2.test.py").splitlines() if x.startswith(" T=")][0]
test = ("from pathlib import Path\n"
        "def test(run,kit):\n"
        " g=run.__globals__;tb,tc=g['tuned_bounds'],g['tuned_core']\n"
        " for n in ('shop_core_a','shop_trial_price3'):exec(compile(Path('tools/'+n+'/logic.py').read_bytes(),'<'+n+'>','exec'),g)\n"
        " old=g['bounds'];g['_prev_bounds2']=old;g['bounds']=tb;g['_prev_core']=lambda a,k:'PREV';g['_core']=tc;g['shop_intake']=lambda a:'SHOP' if a.get('claimed_from')=='X' else None\n"
        + pline + "\n"
        " U=lambda s,r,c,h:dict(sku=s,list_price=r,cost=c,supplied_at=T-h*3600)\n"
        " for h in (1,25,41):\n"
        "  f=U('G4e4eabdb',649000,401327,h);lo,hi=old(f,P,T);assert tb(f,P,T)==(lo,max(lo,min(hi,558140))),h\n"
        "  for u in (U('G84e88e11',767250,471545,h),U('G0667d440',347850,215114,h),U('G9c9f8f94',599000,410478,h)):assert tb(u,P,T)==old(u,P,T),(u,h)\n"
        " assert tb(U('G4e4eabdb',649000,401327,1),P,T)==(519200,558140)\n"
        " no=lambda s,d=None:tc(dict(text=s,data=d or {}),None)\n"
        " r=no('식탁과 의자가 고장 나서 식탁·의자 세트를 찾아요. 매트리스는 필요 없어요');assert r['reply']==g['NO_TABLE'] and r['state']=='completed'\n"
        " assert no('식탁과 식탁용 의자 세트 있나요?')['reply']==g['NO_TABLE']\n"
        " for s in ('사무용 의자 있나요?','클라우드백 T800MQ 식탁 의자로 써도 되나요?','삼성 냉장고 살게요','식탁보 말고 소파'):assert no(s)=='PREV',s\n"
        " assert no('식탁 세트',{'sku':'G2cb8041b'})=='PREV' and tc({'op':'prune_locks'},None)=='PREV' and tc(dict(text='식탁 세트 있나요',claimed_from='X'),None)=='SHOP'\n"
        " return True\n")
wr("shop_tune.test.py", test)
pm = rd("shop_clearance2.permission.yml").replace("name: shop_clearance2", "name: shop_tune")
pm = pm.split("description: ")[0] + ("description: 라이브러리. shop_response가 지문을 확인하고 불러 쓰는 조정(주인 쪽 v19.5: 식탁 세트 문의는 시장에 식탁이 "
                                     "없다고 답하고 결제서를 내지 않음, 삼성 298L 냉장고 첫 제시 상한 558,140원). 직접 부르지 않는다.\n") + "permission:" + pm.split("permission:")[1]
wr("shop_tune.permission.yml", pm)
compile(a + b4 + tp3 + und + clr2 + tune, "v195", "exec")

loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{h(a)}'),('shop_core_b4','{h(b4)}'),('shop_trial_price3','{h(tp3)}'),('shop_understand3','{h(und)}'),('shop_clearance2','{h(clr2)}'),('shop_tune','{h(tune)}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
cur = rd("shop_response.logic.py")
if h(cur).startswith("6fe218e5"):
    wr("shop_response_v194loader.logic.py", cur)      # rollback to v19.4
wr("shop_response.logic.py", loader)

old = "MAIN=frozenset(('G4e4eabdb','G84e88e11','G0667d440','G59e3e5ff'));CATS_FIX={'컴퓨터>':'컴퓨터/비디오게임>'}\n"
pub7 = rep(pub6, old, old + "CAP={'G4e4eabdb':558140}\n")
pub7 = rep(pub7, " if u.get('sku') in MAIN:floor=up(100*(1+c+f['fee_flat']+up(c*f['holding_bp_per_hour']*age,36000000)),100-f['fee_pct']-f['refund_risk_pct']);lo=max(floor,base);hi=min(r,max(lo,r*pct//100))\n",
           " if u.get('sku') in MAIN:floor=up(100*(1+c+f['fee_flat']),100-f['fee_pct']-f['refund_risk_pct']);lo=max(floor,base);hi=min(r,max(lo,r*pct//100))\n")
pub7 = rep(pub7, " if lo<=hi:return hi\n", " cap=CAP.get(u.get('sku'))\n if cap:hi=max(lo,min(hi,cap))\n if lo<=hi:return hi\n")
wr("shop_publicity.v7.logic.py", pub7)
pt = rd("shop_publicity.v6.test.py")
pt = rep(pt, "from logic import BRAND,NAME,make,card,first_price,MAIN,CATS_FIX,CLEAR", "from logic import BRAND,NAME,make,card,first_price,MAIN,CATS_FIX,CLEAR,CAP")
pt = rep(pt, " assert first_price(dict(u,supplied_at=t-40*3600),p,t)==156000\n",
         " assert first_price(dict(u,supplied_at=t-40*3600),p,t)==156000\n"
         " assert first_price(dict(u,sku='G4e4eabdb',list_price=649000,cost=401327),p,t)==558140 and CAP=={'G4e4eabdb':558140}\n"
         " assert first_price(dict(u,sku='G84e88e11',list_price=767250,cost=498405,supplied_at=t-113*3600),p,t)==613800\n")
wr("shop_publicity.v7.test.py", pt)
compile(pub7, "pub7", "exec")
for f in ("shop_tune.logic.py", "shop_tune.test.py", "shop_tune.permission.yml", "shop_response.logic.py", "shop_response_v194loader.logic.py",
          "shop_publicity.v7.logic.py", "shop_publicity.v7.test.py"):
    print(f, len(rd(f)), h(rd(f))[:8])
