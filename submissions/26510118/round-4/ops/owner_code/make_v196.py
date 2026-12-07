"""v19.6 and forum v7 with the C-grade price (the user's call 12/7: "C임을 밝히고 가격을 많이 낮춰도 돼. 포럼v7도 고치고").

C-grade units (supplied as A, two grades lost after 96 h in stock) never sold: 9 checkouts at 96 h or more, 0 paid
(under 48 h: 343 checkouts, 159 paid; 48-96 h: 44, 9 paid). Their price stayed near cost + 4%, about 80% of list, while
the market marks them down to about 54% of cost on the board, charges storage of 12% of cost a day, and they fill the
restock targets so no fresh A unit of the same SKU comes in.
1. New library shop_cgrade (loaded after shop_tune): a C unit asks 50% of list first and haggles down to 40% of list,
   below cost; a reply that shows a C unit says why it is cheap, that it breaks more often than A, and that the 72-hour
   warranty refunds the whole price. shop_tune is unchanged, so the v19.5 loader stays a one-step rollback.
2. Forum v7 (never registered: the model desk failed on 12/4) gets the same first price for C units and says why.
Run: python make_v196.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
rd = lambda n: (HERE / n).read_text(encoding="utf-8")
wr = lambda n, s: (HERE / n).write_text(s, encoding="utf-8", newline="\n")
a, b4, tp3, und, clr2, tune, pub7 = (rd(n) for n in ("shop_core_a.logic.py", "shop_core_b4.logic.py", "shop_trial_price3.logic.py",
                                                      "shop_understand3.logic.py", "shop_clearance2.logic.py", "shop_tune.logic.py",
                                                      "shop_publicity.v7.logic.py"))
assert h(tune).startswith("756303a4") and h(pub7).startswith("a5fada55")


def rep(s, old, new):
    assert s.count(old) == 1, old[:70]
    return s.replace(old, new)


cg = ("C_PCT=(40,50)\n"
      "CNOTE='C등급은 저희 창고에 보관하는 동안 등급이 내려간 상품이라 정가의 절반 이하로 드립니다. A등급보다 고장 날 가능성이 높아, 72시간 안에 고장 나면 전액 환불해 드립니다.'\n"
      "if getattr(globals().get('bounds'),'__name__','')!='c_bounds':_prev_bounds3=globals().get('bounds')\n"
      "if getattr(globals().get('_core'),'__name__','')!='c_core':_prev_core2=globals().get('_core')\n"
      "def c_bounds(u,p,t):\n"
      " v=_prev_bounds3(u,p,t) if _prev_bounds3 else None\n"
      " if v and u.get('grade')=='C':r=u['list_price'];return (r*C_PCT[0]+99)//100,r*C_PCT[1]//100\n"
      " return v\n"
      "def c_core(a,k):\n"
      " y=_prev_core2(a,k)\n"
      " if isinstance(y,dict) and isinstance(y.get('reply'),str) and '현재 C등급' in y['reply'] and CNOTE not in y['reply']:y=dict(y,reply=y['reply']+'\\n'+CNOTE)\n"
      " return y\n"
      "bounds=c_bounds\n"
      "_core=c_core\n"
      "def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}\n")
wr("shop_cgrade.logic.py", cg)
test = ("def test(run,kit):\n"
        " g=run.__globals__;cb,cc=g['c_bounds'],g['c_core']\n"
        " u=dict(sku='G84e88e11',list_price=767250,cost=498405,grade='C')\n"
        " g['_prev_bounds3']=lambda u,p,t:(519392,613800)\n"
        " assert cb(u,None,0)==(306900,383625) and cb(dict(u,grade='B'),None,0)==(519392,613800) and cb(dict(u,grade='A'),None,0)==(519392,613800)\n"
        " assert cb(dict(u,list_price=299000),None,0)==(119600,149500)\n"
        " g['_prev_bounds3']=lambda u,p,t:None\n"
        " assert cb(u,None,0) is None\n"
        " g['_prev_core2']=lambda a,k:a\n"
        " r=cc(dict(reply='삼성 건조기 / 현재 C등급 / 383,625원 / 72시간 보증 포함',state='input_required'),None)\n"
        " assert r['reply'].endswith('\\n'+g['CNOTE']) and r['state']=='input_required'\n"
        " assert cc(dict(r),None)['reply'].count(g['CNOTE'])==1\n"
        " assert cc(dict(reply='현재 A등급'),None)=={'reply':'현재 A등급'} and cc('x',None)=='x'\n"
        " assert run({},kit)['ok'] is False\n"
        " return True\n")
wr("shop_cgrade.test.py", test)
pm = rd("shop_tune.permission.yml").replace("name: shop_tune", "name: shop_cgrade")
pm = pm.split("description: ")[0] + ("description: 라이브러리. shop_response가 지문을 확인하고 불러 쓰는 C등급 정리 값(주인 쪽 v19.6: 보관 중 C등급이 된 "
                                     "상품은 첫 제시 정가 50%, 흥정 바닥 정가 40%, 답에 C등급인 까닭·고장 가능성·72시간 전액 환불을 밝힘). 직접 부르지 않는다.\n") + "permission:" + pm.split("permission:")[1]
wr("shop_cgrade.permission.yml", pm)
compile(a + b4 + tp3 + und + clr2 + tune + cg, "v196", "exec")

loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{h(a)}'),('shop_core_b4','{h(b4)}'),('shop_trial_price3','{h(tp3)}'),('shop_understand3','{h(und)}'),('shop_clearance2','{h(clr2)}'),('shop_tune','{h(tune)}'),('shop_cgrade','{h(cg)}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
cur = rd("shop_response.logic.py")
if h(cur).startswith("6107f53f"):
    wr("shop_response_v195loader.logic.py", cur)      # rollback to v19.5
assert h(rd("shop_response_v195loader.logic.py")).startswith("6107f53f")
wr("shop_response.logic.py", loader)

pub = rep(pub7, " if any(type(v)!=int for v in (r,c,at)) or not 0<c<=r or not 0<at<=t:return\n x=CLEAR",
          " if any(type(v)!=int for v in (r,c,at)) or not 0<c<=r or not 0<at<=t:return\n if u.get('grade')=='C':return r*50//100\n x=CLEAR")
pub = rep(pub, "  name=u['name'];g=u['grade'];w='72시간 보증, 배송·설치비 없음'\n",
          "  name=u['name'];g=u['grade'];w='72시간 보증, 배송·설치비 없음';gl=g+'등급'+('(보관 중 하락·할인)' if g=='C' else '')\n")
line = [x for x in pub.splitlines() if x.startswith("  variants=")][0]
assert line.count("{g}등급") == 3
pub = rep(pub, line, line.replace("{g}등급", "{gl}"))
wr("shop_publicity.v7c.logic.py", pub)
c_asserts = (" c=dict(u,sku='G84e88e11',unit='c',name='삼성 건조기',grade='C',list_price=767250,cost=498405,supplied_at=t-120*3600)\n"
             " assert first_price(c,p,t)==383625 and first_price(dict(c,grade='B'),p,t)==613800\n"
             " x=make({'units':[c]},'G84e88e11',p,['가전'],{},[],t);assert x['ok'] and '383,625원' in x['text'] and 'C등급(보관 중 하락·할인)' in x['text']\n")
for src, dst in (("shop_publicity.v7s.test.py", "shop_publicity.v7cs.test.py"), ("shop_publicity.v7full.test.py", "shop_publicity.v7cfull.test.py")):
    s = rd(src)
    s = rep(s, " assert run({'op':'post'},kit)['error']=='sandbox_no_publish'", c_asserts + " assert run({'op':'post'},kit)['error']=='sandbox_no_publish'")
    s = s.replace("# Short registration test for forum v7 (owner side, 12/4): v7 = v6 + the fridge first-offer cap and the main-line floor\n"
                  "# without holding.",
                  "# Short registration test for forum v7 (owner side, 12/4, C grade 12/7): v7 = v6 + the fridge first-offer cap, the main-line\n"
                  "# floor without holding, and C-grade units at 50% of list.")
    s = s.replace("(shop_publicity.v7full.test.py)", "(shop_publicity.v7cfull.test.py)")
    wr(dst, s)
compile(pub, "pub7c", "exec")
wr("shop_publicity.logic.py", pub)
wr("shop_publicity.test.py", rd("shop_publicity.v7cs.test.py"))
for f in ("shop_cgrade.logic.py", "shop_cgrade.test.py", "shop_cgrade.permission.yml", "shop_response.logic.py", "shop_response_v195loader.logic.py",
          "shop_publicity.logic.py", "shop_publicity.test.py", "shop_publicity.v7cfull.test.py"):
    print(f, len(rd(f)), h(rd(f))[:8])
print("shop_cgrade full:", h(cg))
