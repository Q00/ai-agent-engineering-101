"""v18.3 as a small extra library instead of a new second half.

shop_core_b5 (16,681 characters) was cut off when the agent forged it: the main model's output limit is smaller than
that file (13:26). The price rule is the only change from b4, so it goes into its own library `shop_trial_price`
(about 1,500 characters) and the loader execs shop_core_a, the registered shop_core_b4 and then shop_trial_price;
its `bounds` replaces the one from a, exactly as in b5. Run: python make_v183_split.py (after make_v183.py, which
writes the rule into b5; this script takes the rule text from make_v183.py so both stay the same).
"""
import hashlib
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
a_cur = (HERE / "shop_core_a.logic.py").read_text(encoding="utf-8")
b4 = (HERE / "shop_core_b4.logic.py").read_text(encoding="utf-8")
assert hashlib.sha256(a_cur.encode()).hexdigest().startswith("0eb031e2")
assert hashlib.sha256(b4.encode()).hexdigest().startswith("c57b4588")
src = (HERE / "make_v183.py").read_text(encoding="utf-8")
rule = re.search(r"rule = r'''(.*?)'''", src, re.S).group(1)
lib = rule + "def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}\n"
compile(a_cur + b4 + lib, "v183split", "exec")
(HERE / "shop_trial_price.logic.py").write_text(lib, encoding="utf-8", newline="\n")

test = r'''from pathlib import Path
def test(run,kit):
 g=run.__globals__;mine=g['bounds']
 exec(compile(Path('tools/shop_core_a/logic.py').read_bytes(),'<shop_core_a>','exec'),g);old=g['bounds'];g['bounds']=mine
 T=1795920000;P={'fixed':{'fee_flat':210,'fee_pct':1,'refund_risk_pct':3,'holding_bp_per_hour':50,'retail_cap_pct':100,'first_markdown_pct_of_retail':90,'late_markdown_hours':40,'late_pct_of_retail':80},'adjustable':{'first_markdown_hours':24,'haggle_pct':80,'restock_targets':{'G9718023b':{'target':1,'expected_price':1949700},'G0667d440':{'target':3,'expected_price':313065}}}}
 U=lambda s,r,c,h:dict(sku=s,list_price=r,cost=c,supplied_at=T-h*3600)
 for h in (1,5,25,41):
  for u in (U('G0667d440',347850,219860,h),U('G4e4eabdb',649000,444177,h),U('G84e88e11',767250,438080,h),U('G59e3e5ff',195010,116654,h)):assert mine(u,P,T)==old(u,P,T),(u,h)
 assert mine(U('G9718023b',2699000,1681498,5),P,T)==(1949700,2429100)
 assert mine(U('G9c9f8f94',599000,429323,5),P,T)==(479200,539100)
 lo,hi=mine(U('G9718023b',2699000,1681498,30),P,T);assert lo==-(-100*(1+1681498+210)//96) and hi==2429100
 assert lo<old(U('G9718023b',2699000,1681498,30),P,T)[0]
 return True
'''
(HERE / "shop_trial_price.test.py").write_text(test, encoding="utf-8", newline="\n")
(HERE / "shop_trial_price.permission.yml").write_text(
    "name: shop_trial_price\n"
    "description: 라이브러리. shop_response가 지문을 확인하고 불러 쓰는 시험 품목 값 규칙(주인 쪽 v18.3: 주력 4종 외는 첫 제시 정가 90%, 흥정 하한 예상가, 보관비로 하한이 오르지 않음). 직접 부르지 않는다.\n"
    "permission:\n  timeout: 10\nlogic: logic.py\ntest: test.py\n", encoding="utf-8", newline="\n")

h = lambda s: hashlib.sha256(s.encode()).hexdigest()
loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{h(a_cur)}'),('shop_core_b4','{h(b4)}'),('shop_trial_price','{h(lib)}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
(HERE / "shop_response.logic.py").write_text(loader, encoding="utf-8", newline="\n")
print("lib", len(lib), h(lib)[:8], "test", h(test)[:8], "loader", len(loader), h(loader)[:8])
