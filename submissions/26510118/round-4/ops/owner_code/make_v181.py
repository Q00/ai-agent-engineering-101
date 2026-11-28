"""Build v18.1 as a new second library (shop_core_b3) plus a loader, leaving shop_core_a and shop_core_b2 untouched.

The loader checks the hashes of shop_core_a and shop_core_b3 and execs them in that order, so a function defined in
b3 replaces the one of the same name from a (b3 redefines wanted_words). Changes against v18 (shop_core_b2):

1. Returning customers: the 5% applies to our own price ladder only. A price the customer states (often our own
   discounted price said back) is taken as it is, never discounted again. Floor unchanged.
2. The greeting is said once per visit of a name (kept in talk_memory under a greet: key for 30 minutes after the
   last message), not once per conversation context. A returning customer's warranty claim (an order number, or a
   fault or refund request together with a sign of a past purchase here) goes to the main model (report/defer) without the greeting or a new quote.
3. Answers for condition questions asked often and left open: old-item pickup, size, new or used, maker warranty,
   returns and exchanges. They join the talk rules' FAQ in code and are always included in a quote reply.
4. A phrase like "X나 Y는 찾는 게 아닙니다" or "X 같은 다른 가전은 필요 없습니다" excludes X even with words between.
5. Item scope: the catalog's computer category is '컴퓨터/비디오게임>', not '컴퓨터>'. PC, 피씨, 조립 PC and 데스크탑
   are read as 컴퓨터.
6. A customer naming a SKU code we hold no unit of hears that it is not in stock now and when the next window
   opens (the inquiry is logged), instead of being asked for one product code.
Run: python make_v181.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
a_cur = (HERE / "shop_core_a.logic.py").read_text(encoding="utf-8")
b2 = (HERE / "shop_core_b2.logic.py").read_text(encoding="utf-8")
assert hashlib.sha256(a_cur.encode()).hexdigest().startswith("0eb031e2"), "shop_core_a differs from the registered one"
assert hashlib.sha256(b2.encode()).hexdigest().startswith("04fd1102"), "shop_core_b2 differs from the registered one"

helpers = r'''FAQ2={'pickup':[r'수거|폐기|폐가전|회수','기존 제품 수거·폐기는 해 드리지 못해요. 기존 제품은 직접 처리해 주셔야 합니다.'],
 'size':[r'치수|크기|규격|가로|세로|높이|깊이|사이즈(?:가|는|를|도|와|랑)?\s*(?:어떻|알려|얼마|몇|확인)','크기는 상품명에 적힌 규격(사이즈·용량·인치)으로 안내드려요. 상세 치수표는 시장 카탈로그에 없어 따로 드리지 못합니다.'],
 'new':[r'새\s*(?:제품|상품|것)|신품|미개봉|중고|리퍼|전시','새 제품 여부는 시장이 따로 표시하지 않아 상태 등급으로 안내드려요. 저희는 A등급(가장 좋은 상태)만 들이고, 안내한 현재 등급이 결제서에도 그대로 적힙니다.'],
 'maker':[r'제조사|무상\s*(?:수리|as)','제조사 보증은 저희가 약속드릴 수 없어요. 저희 가게의 72시간 보증은 책임지고 지킵니다.'],
 'returns':[r'반품|교환','반품·교환은 72시간 보증으로 처리해요. 그 안에 고장 나면 교환 대신 받은 금액 그대로 환불해 드립니다.']}
CATS_FIX={'컴퓨터>':'컴퓨터/비디오게임>'}
PCW=r'(?<![a-z0-9])(?:조립\s*)?(?:pc|피씨)(?![a-z0-9])|데스크\s*(?:탑|톱)'
ORDER=r'(?<![a-z0-9])o-[0-9a-f]{12}(?![0-9a-f])'
BROKE=r'고장\s*(?:났|나서|난|입니다|이에요)|불량(?:이|입니다|이에요|품)|작동하지\s*않|안\s*켜'
CLAIMV=r'(?:환불|교환|보증\s*처리).{0,15}?(?:해\s*주|처리|요청|부탁|어떻게|진행|받을|해야)'
PURCH=r'산\s*지|샀|구매한|구입한|(?:구매|구입)\s*후|저번에|지난번에|주문\s*번호|영수증|송금\s*내역|받은\s*(?:지|뒤|후)'
NEGW=r'\s*(?:이|가|은|는|을|를)?\s*(?:아니|아닙|말고|필요\s*없|찾는\s*(?:물건|게|것)이?\s*(?:아니|아닙))'
NEGT=r'(?:은|는|도)\s*(?:찾는\s*(?:물건|게|것)이?\s*(?:아니|아닙)|필요\s*(?:없|하지\s*않)|권하지\s*않|안\s*(?:살\s*(?:게|거|래)|사(?:요|겠|고|려|지)))|(?<=[가-힣])(?:으)?로\s*대신\s*(?:하진|하지는|하지)\s*않'
BOUND=r'[.?!\n,]|(?:에는|는데|지만|으면|다면|면서|니까|아니니|으니)\s|(?:하|시|있|없|주|되|않|았|었|겠)고\s|(?:나|해|와|어|아|져|여)서\s'
def neg_spans(s):
 v=[]
 for x in re.finditer(NEGT,s):
  cut=max([0]+[y.end() for y in re.finditer(BOUND,s[:x.start()])])
  if x.start()-cut<=30:v.append((cut,x.start()))
 return v
def wanted_words(r,s):
 sp=neg_spans(s)
 return [w for w in r['words'] if any(not re.match(re.escape(w)+NEGW,s[i:]) and not any(a<=i<b for a,b in sp) for i in (y.start() for y in re.finditer(re.escape(w),s)))]
def rules181(r):return dict(r,categories=[CATS_FIX.get(c,c) for c in r['categories']],faq={**r['faq'],**FAQ2})
def greet_key(name):return 'greet:'+hashlib.sha256(name.encode()).hexdigest()[:32] if name else ''
def claim(s):return bool(re.search(ORDER,s) or (re.search(BROKE,s) or re.search(CLAIMV,s)) and re.search(PURCH,s))
'''


def rep(s, old, new, cnt=1):
    assert s.count(old) == cnt, (old[:70], s.count(old))
    return s.replace(old, new)


b = b2
# 2. a returning customer's claim goes to the main model before anything else is said
b = rep(b, " if re.search(PAID,s):return report()\n",
        " if re.search(PAID,s):return report()\n ret=returning(name)\n if ret and claim(s):return report()\n")
# 1. the discounted ladder; a stated price is taken as it is
b = rep(b, " ret=returning(name)\n def respond(", " def respond(")
b = rep(b, "  return out('\\n'.join([x for x in (g,text,*tail) if x]),end,j)\n",
        "  return out('\\n'.join([x for x in (g,text,*tail) if x]),end,j)\n"
        " def pr(u,z,b):\n"
        "  if not ret:return price(u,p,t,z,b)\n"
        "  v=bounds(u,p,t);n=price(u,p,t,z,None)\n"
        "  if not v or not n:return\n"
        "  n=max(v[0],n*95//100)\n"
        "  return (b if b>=v[0] else None) if b and b<n else n\n")
for ind in ("  ", "   "):
    b = rep(b, f"{ind}n=price(u,p,t,z,b)\n{ind}if n:A.setdefault(u['sku'],(u,disc(u,p,t,n) if ret else n))\n"
               f"{ind}elif b and (n0:=price(u,p,t,0,None)):below=below or (u,n0)\n",
            f"{ind}n=pr(u,z,b)\n{ind}if n:A.setdefault(u['sku'],(u,n))\n{ind}elif b and (n0:=pr(u,0,None)):below=below or (u,n0)\n")
b = rep(b, "  if b and n==b and b<price(u,p,t,0,None):line+=", "  if b and n==b and b<pr(u,0,None):line+=")
# 6. a named SKU with no unit in our stock: say it is not here now and when the next window opens (was "one code please")
b = rep(b, "   if len(chosen)!=1 and (chosen or code):return respond(F+M['one'])\n",
        "   if code and not chosen and not any(u['sku'].casefold()==code and scope(u) for u in U.values()):\n"
        "    add('inquiries',at=t,item=code,budget=b,claimed_from=name);w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return respond(F+M['unavailable'].format(window=v),True)\n"
        "   if len(chosen)!=1 and (chosen or code):return respond(F+M['one'])\n")
# 3. condition answers are always part of a quote
b = rep(b, " return respond(('' if detail else F)+'\\n'.join(offer(*v)", " return respond(F+'\\n'.join(offer(*v)")
# 3 and 5. rules with the computer category and the FAQ additions; PC words read as 컴퓨터
b = rep(b, "   r,p=load('talk_rules'),load('policy');M=r['msg'];s=str(a.get('text') or '')[:1500].casefold().strip();",
        "   r,p=rules181(load('talk_rules')),load('policy');M=r['msg'];s=re.sub(PCW,'컴퓨터',str(a.get('text') or '')[:1500].casefold().strip());")
# 2. greeting once per visit of a name
b = rep(b, "m=mem.setdefault(key,{});m['at']=t\n",
        "m=mem.setdefault(key,{});m['at']=t\n   gk=greet_key(name)\n   if gk and mem.get(gk,{}).get('greeted'):m['greeted']=True\n")
b = rep(b, "   save('talk_memory',mem);return y\n",
        "   if gk and m.get('greeted'):mem[gk]=dict(at=t,greeted=True)\n   save('talk_memory',mem);return y\n")

b3 = helpers + b
compile(a_cur + b3, "v181", "exec")
(HERE / "shop_core_b3.logic.py").write_text(b3, encoding="utf-8", newline="\n")

ha = hashlib.sha256(a_cur.encode()).hexdigest()
hb3 = hashlib.sha256(b3.encode()).hexdigest()
loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{ha}'),('shop_core_b3','{hb3}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
v18 = (HERE / "shop_response.logic.py").read_text(encoding="utf-8")
if "shop_core_b2" in v18:
    (HERE / "shop_response_v18loader.logic.py").write_text(v18, encoding="utf-8", newline="\n")   # rollback to v18
(HERE / "shop_response.logic.py").write_text(loader, encoding="utf-8", newline="\n")

perm = (HERE / "shop_core_b2.permission.yml").read_text(encoding="utf-8")
perm = rep(perm, "name: shop_core_b2", "name: shop_core_b3")
perm = rep(perm, "뒤 절반(주인 쪽 v17.1: 단골 인사·5% 할인)", "뒤 절반(주인 쪽 v18.1: 단골 할인 겹침 수정·조건 답변·부정 범위·컴퓨터 범위)")
(HERE / "shop_core_b3.permission.yml").write_text(perm, encoding="utf-8", newline="\n")
print("b3", len(b3), hb3[:8], "loader", len(loader), hashlib.sha256(loader.encode()).hexdigest()[:8])
