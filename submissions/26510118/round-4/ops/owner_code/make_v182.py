"""Build v18.2 as shop_core_b4 (shop_core_b3 plus five small fixes) and its loader; shop_core_a, b3 stay registered.

1. A returning customer asking whether a refund was processed, sent or received ("환불이 처리됐는지", "환불 입금")
   goes to the main model like a claim (11/29 12:09 got the greeting and a new quote). '결제 해시', '거래 해시',
   '원 결제액' and '기존 주문·매트리스·결제' also count as signs of a past purchase.
2. "X나 Y 말고" excludes X (08:29 and 11:45 showed the dryer to washer seekers). "말고도" is not a negation.
3. A message that says only '본체' (no item word, no phone, laptop or washer) together with computer words (사양,
   그래픽, 조립, 윈도우, RAM...) and no tablet, console, printer or camera is read as 컴퓨터 본체 (12:42 a customer
   haggling over the PC heard "no stock"; a first rule without the computer words sold the PC to a tablet seeker in
   replay). '기존 매트리스' is not a purchase sign (it is the customer's old mattress).
4. Phones and laptops: the market catalog has only their accessories (no body at 10만 or more), so the answer says no
   shop can sell the body, instead of "we do not sell it".
5. 텔레비전 and 티비 are read as tv, the word that names our TV.
Run: python make_v182.py
"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
a_cur = (HERE / "shop_core_a.logic.py").read_text(encoding="utf-8")
b3 = (HERE / "shop_core_b3.logic.py").read_text(encoding="utf-8")
assert hashlib.sha256(a_cur.encode()).hexdigest().startswith("0eb031e2"), "shop_core_a differs from the registered one"
assert hashlib.sha256(b3.encode()).hexdigest().startswith("fd17bcc8"), "shop_core_b3 differs from the registered one"


def rep(s, old, new, cnt=1):
    assert s.count(old) == cnt, (old[:70], s.count(old))
    return s.replace(old, new)


b = b3
# 1. purchase signs and refund-status questions
b = rep(b, "PURCH=r'산\\s*지|샀|구매한|구입한|(?:구매|구입)\\s*후|저번에|지난번에|주문\\s*번호|영수증|송금\\s*내역|받은\\s*(?:지|뒤|후)'\n",
        "PURCH=r'산\\s*지|샀|구매한|구입한|(?:구매|구입)\\s*후|저번에|지난번에|주문\\s*번호|영수증|송금\\s*내역|받은\\s*(?:지|뒤|후)"
        "|결제\\s*(?:거래\\s*)?해시|거래\\s*해시|원\\s*결제액|기존\\s*(?:주문|결제)'\n"
        "REFST=r'환불.{0,12}?(?:처리\\s*(?:됐|되었|여부|상황|해)|완료|됐는지|되었는지|들어오|입금|송금|보내\\s*주|해\\s*주)'\n")
b = rep(b, "def claim(s):return bool(re.search(ORDER,s) or (re.search(BROKE,s) or re.search(CLAIMV,s)) and re.search(PURCH,s))\n",
        "def claim(s):return bool(re.search(ORDER,s) or re.search(REFST,s) or (re.search(BROKE,s) or re.search(CLAIMV,s)) and re.search(PURCH,s))\n"
        "BODY='시장 카탈로그에는 그 본체가 없고 액세서리만 있어 어느 가게도 팔 수 없습니다.'\n"
        "def norm182(r,s):\n"
        " s=re.sub(r'텔레비전|티비','tv',s)\n"
        " if '본체' in s and not re.search(MISS,s) and not wanted_words(r,s) and re.search(r'사양|cpu|그래픽|게이밍|게임용|조립|윈도우|ram|ssd|메모리',s)"
        " and not re.search(r'태블릿|아이패드|게임기|콘솔|프린터|카메라',s):s=s.replace('본체','컴퓨터 본체',1)\n"
        " return s\n"
        "def catalog_missing(c,s):\n"
        " x=read(c,'catalog')\n"
        " if isinstance(x,dict):x=next((x[z] for z in ('items','catalog','skus','products') if z in x),x)\n"
        " if isinstance(x,dict):x=list(x.values())\n"
        " if not isinstance(x,list) or not x or any(not isinstance(v,dict) or not isinstance(v.get('name'),str) for v in x):raise ValueError('catalog unavailable')\n"
        " norm=lambda v:re.sub(r'\\s+','',v.casefold());names=[norm(v['name']) for v in x];big=[norm(v['name']) for v in x if type(v.get('list_price')) is int and v['list_price']>=100000];result=[]\n"
        " for q in dict.fromkeys(re.findall(MISS,s)):\n"
        "  phones=('휴대전화','휴대폰','스마트폰','핸드폰');body=norm(q) in phones or norm(q)=='노트북';words=phones if norm(q) in phones else (norm(q),)\n"
        "  hit=any(w in n for w in words for n in (big if body else names))\n"
        "  result.append(q+(': 해당 품목은 현재 판매하지 않습니다.' if hit else ': '+(BODY if body else ABSENT)))\n"
        " return result\n")
# 2. "X나 Y 말고"
b = rep(b, "|(?<=[가-힣])(?:으)?로\\s*대신\\s*(?:하진|하지는|하지)\\s*않'\n",
        "|(?<=[가-힣])(?:으)?로\\s*대신\\s*(?:하진|하지는|하지)\\s*않|(?<=[가-힣])\\s*(?:은|는)?\\s*말고(?!도)'\n")
b = rep(b, "NEGW=r'\\s*(?:이|가|은|는|을|를)?\\s*(?:아니|아닙|말고|", "NEGW=r'\\s*(?:이|가|은|는|을|를)?\\s*(?:아니|아닙|말고(?!도)|")
# 3 and 5. normalise the message once the rules are loaded
b = rep(b, "s=re.sub(PCW,'컴퓨터',str(a.get('text') or '')[:1500].casefold().strip());",
        "s=norm182(r,re.sub(PCW,'컴퓨터',str(a.get('text') or '')[:1500].casefold().strip()));")

b4 = b
compile(a_cur + b4, "v182", "exec")
(HERE / "shop_core_b4.logic.py").write_text(b4, encoding="utf-8", newline="\n")
ha = hashlib.sha256(a_cur.encode()).hexdigest()
hb4 = hashlib.sha256(b4.encode()).hexdigest()
loader = ("from pathlib import Path\nfrom hashlib import sha256\n"
          f"for n,h in (('shop_core_a','{ha}'),('shop_core_b4','{hb4}')):\n"
          " b=Path('tools/'+n+'/logic.py').read_bytes()\n"
          " if sha256(b).hexdigest()!=h:raise ValueError(n+' mismatch')\n"
          " exec(compile(b,'<'+n+'>','exec'),globals())\n"
          "def run(args,kit):return _core(args,kit)\n")
cur = (HERE / "shop_response.logic.py").read_text(encoding="utf-8")
if "shop_core_b3" in cur:
    (HERE / "shop_response_v181loader.logic.py").write_text(cur, encoding="utf-8", newline="\n")      # rollback to v18.1
    (HERE / "shop_response_v181.test.py").write_text((HERE / "shop_response.test.py").read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
(HERE / "shop_response.logic.py").write_text(loader, encoding="utf-8", newline="\n")
perm = (HERE / "shop_core_b3.permission.yml").read_text(encoding="utf-8")
perm = rep(perm, "name: shop_core_b3", "name: shop_core_b4")
perm = rep(perm, "(주인 쪽 v18.1: 단골 할인 겹침 수정·조건 답변·부정 범위·컴퓨터 범위)", "(주인 쪽 v18.2: v18.1 + 환불 상태 문의 넘김·'말고' 부정·본체=컴퓨터·휴대폰 노트북 정직 답·텔레비전=tv)")
(HERE / "shop_core_b4.permission.yml").write_text(perm, encoding="utf-8", newline="\n")
print("b4", len(b4), hb4[:8], "loader", hashlib.sha256(loader.encode()).hexdigest()[:8])
