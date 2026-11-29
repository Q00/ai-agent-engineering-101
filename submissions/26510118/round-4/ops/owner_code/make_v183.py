"""Build v18.3 as shop_core_b5 (shop_core_b4 plus a price rule for trial items) and its loader.

The user's call (11/29 13:30): the expensive stock we buy must sell. Holding costs 0.5% of cost an hour and the grade
drops every 48 hours, and the old floor counted the holding cost so far, so a slow item's floor rose the longer it sat
(the PC, cost 1,681,498: about 196만 after 24 hours) while its first offer stayed at list (2,699,000, budgets 120~250만).

b5 redefines `bounds` (the price range every quote, haggle step and budget check uses). The four main SKUs keep the
exact old formula. Every other SKU (the trial items) gets:
- first offer at most 90% of list (lower if the markdown schedule is already lower);
- the haggle floor at the expected_price in policy restock_targets when that is below the usual 80% floor;
- a floor of cost + fee + 3% risk without the holding cost so far, so it no longer rises while the item waits.
After the first markdown (24 h) the usual rule drops the 80% floor, so a trial item can then be sold down to that
break-even floor. Run: python make_v183.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
a_cur = (HERE / "shop_core_a.logic.py").read_text(encoding="utf-8")
b4 = (HERE / "shop_core_b4.logic.py").read_text(encoding="utf-8")
assert hashlib.sha256(a_cur.encode()).hexdigest().startswith("0eb031e2"), "shop_core_a differs from the registered one"
assert hashlib.sha256(b4.encode()).hexdigest().startswith("c57b4588"), "shop_core_b4 differs from the registered one"

rule = r'''MAIN=frozenset(('G4e4eabdb','G84e88e11','G0667d440','G59e3e5ff'))
TRIAL_PCT=90
def bounds(u,p,t):
 f,a=p['fixed'],p['adjustable'];r,c,at=(u[k] for k in ('list_price','cost','supplied_at'));up=lambda x,y:(x+y-1)//y
 if any(type(v)!=int for v in (r,c,at)) or not 0<c<=r or not 0<at<=t:return
 age=t-at;mid=age>=3600*a['first_markdown_hours'];pct=f['late_pct_of_retail'] if age>=3600*f['late_markdown_hours'] else f['first_markdown_pct_of_retail'] if mid else f['retail_cap_pct']
 base=0 if mid else up(r*a['haggle_pct'],100)
 if u.get('sku') in MAIN:
  floor=up(100*(1+c+f['fee_flat']+up(c*f['holding_bp_per_hour']*age,36000000)),100-f['fee_pct']-f['refund_risk_pct']);lo=max(floor,base);hi=min(r,max(lo,r*pct//100))
 else:
  floor=up(100*(1+c+f['fee_flat']),100-f['fee_pct']-f['refund_risk_pct'])
  e=((a.get('restock_targets') or {}).get(u.get('sku')) or {}).get('expected_price')
  lo=max(floor,min(base,e) if type(e) is int and e>0 else base);hi=min(r,max(lo,r*min(pct,TRIAL_PCT)//100))
 if lo<=hi:return lo,hi
'''


def rep(s, old, new, cnt=1):
    assert s.count(old) == cnt, (old[:70], s.count(old))
    return s.replace(old, new)


b5 = rep(b4, "def decide(", rule + "def decide(")
compile(a_cur + b5, "v183", "exec")
(HERE / "shop_core_b5.logic.py").write_text(b5, encoding="utf-8", newline="\n")
ha = hashlib.sha256(a_cur.encode()).hexdigest()
hb5 = hashlib.sha256(b5.encode()).hexdigest()
loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{ha}'),('shop_core_b5','{hb5}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
cur = (HERE / "shop_response.logic.py").read_text(encoding="utf-8")
if "shop_core_b4" in cur:
    (HERE / "shop_response_v182loader.logic.py").write_text(cur, encoding="utf-8", newline="\n")      # rollback to v18.2
    (HERE / "shop_response_v182.test.py").write_text((HERE / "shop_response.test.py").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
(HERE / "shop_response.logic.py").write_text(loader, encoding="utf-8", newline="\n")
perm = (HERE / "shop_core_b4.permission.yml").read_text(encoding="utf-8")
perm = rep(perm, "name: shop_core_b4", "name: shop_core_b5")
perm = rep(perm, "(주인 쪽 v18.2: v18.1 + 환불 상태 문의 넘김·'말고' 부정·본체=컴퓨터·휴대폰 노트북 정직 답·텔레비전=tv)",
           "(주인 쪽 v18.3: v18.2 + 시험 품목 값 규칙 — 주력 4종 외는 첫 제시 정가 90%, 흥정 하한 예상가, 보관비로 하한이 오르지 않음)")
(HERE / "shop_core_b5.permission.yml").write_text(perm, encoding="utf-8", newline="\n")
print("b5", len(b5), hb5[:8], "loader", hashlib.sha256(loader.encode()).hexdigest()[:8])
