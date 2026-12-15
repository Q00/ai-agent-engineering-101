"""Build shop_response.v17.py from shop_response.flat.py (the live chain as one file) with the sales-path fixes.

Each change asserts that its anchor occurs exactly once, so a changed base fails loudly instead of patching the wrong
place. Run: python make_v17.py
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
src = (HERE / "shop_response.flat.py").read_text(encoding="utf-8")


def rep(old, new, cnt=1):
    global src
    n = src.count(old)
    assert n == cnt, (old[:80], n)
    src = src.replace(old, new)


# helpers, placed before customer_tag
rep(r"def customer_tag(name):", r'''NEG=r'\s*(?:이|가|은|는|을|를)?\s*(?:아니|말고|필요\s*없|찾는\s*(?:물건|게|것)이?\s*아니)'
BUYISH=r'구매\s*(?:를\s*)?(?:검토|고려|진행|하려|할\s*(?:게|예정|생각))|(?:으)?로\s*구매|사려고|살\s*(?:생각|의향|예정)|구매\s*의향'
ASK=r'알려\s*주'
ADDR_ONLY=r'주소만|보내실\s*필요(?:는|가)?\s*없|필요\s*없(?:고|어요|습니다)'
ASKQ=r'결제서[^.?!\n]{0,12}(?:가격|금액|최종|조건|내용|정보|방법)[^.?!\n]{0,8}알려'
SERIES_STOP=('일반형','무료설치','방문설치','설치배송','스프링','삼성','지누스','캐리어','장인가구','클라우드백')
def wanted_words(r,s):return [w for w in r['words'] if s.count(w)>len(re.findall(re.escape(w)+NEG,s))]
def head(r,name):
 n=name.casefold();hit=[(n.rfind(w),w) for w in r['words'] if w in n]
 return max(hit)[1] if hit else ''
def series(U,s,r):
 tok={}
 for u in U.values():
  for w in set(re.findall(r'[가-힣]{3,}|[a-z]{4,}',u['name'].casefold()))-set(r['words'])-set(SERIES_STOP):tok.setdefault(w,set()).add(u['sku'].casefold())
 if refs(s)[0]:return ''
 n={}
 for w,v in tok.items():
  if len(v)==1 and w in s:x=next(iter(v));n[x]=n.get(x,0)+1
 best=[x for x,c in n.items() if c>=2]
 return best[0] if len(best)==1 else ''
def customer_tag(name):''')

# (2a) "지갑 주소와 ..." is a wallet question too
rep(r"WALLET_Q=r'지갑\s*주소(?:만|를|가|는|도)?\s*", r"WALLET_Q=r'지갑\s*주소(?:와|과|랑|및)[^.?!\n]{0,40}(?:알려|보내|주세요|부탁|확인)|지갑\s*주소(?:만|를|가|는|도)?\s*")

# (2b) a wallet question that comes with buying intent is answered with a checkout plus the address
rep(" if re.search(WALLET_Q,s) and not re.search(ALERT,s) and not h('report'):\n",
    " wallet_q=bool(re.search(WALLET_Q,s) and not re.search(ALERT,s) and not h('report'))\n"
    " if wallet_q and (not re.search(BUYISH+'|'+EXPLICIT+r'|결제서.{0,16}(?:부탁|보내|발급|주세)',s) and not h('invoice_req') or re.search(ADDR_ONLY,s)):\n")

# (3a) a negated item word ("매트리스가 아니라", "의자는 찾는 물건이 아니에요") is not what the customer wants
rep(" wanted=next((w for w in r['words'] if w in s and not re.search(MISS+'|'+EXTRA_SCOPE,w)), '')",
    " wanted=next((w for w in wanted_words(r,s) if not re.search(MISS+'|'+EXTRA_SCOPE,w)), '')")
rep("q=next((w for w in r['words'] if w in s),'')", "q=next(iter(wanted_words(r,s)),'')")

# (3d) "결제서 최종가격도 알려주세요" asks a question; it does not ask for a checkout
rep(r"need=h('invoice_req') or re.search(r'결제서.{0,16}(?:부탁|보내\s*주|보내주세요|주세|발급|받을\s*수)',s)",
    r"sq=re.sub(ASK,'알려',s) if re.search(ASKQ,s) else s;need=h('invoice_req') or re.search(r'결제서.{0,16}(?:부탁|보내\s*주|보내주세요|주세|발급|받을\s*수)',sq)")
rep(r"yes=next((z for v in re.findall(r'[^.?!\n]+[.?!]?',s) if",
    r"yes=next((z for v in re.findall(r'[^.?!\n]+[.?!]?',sq) if")

# (2c) "구매를 검토 중", "이 조건으로 구매" count as buying
rep(" buy=bool((order or need or explicit or yes and", " buy=bool((order or need or explicit or re.search(BUYISH,s) or yes and")

# (5) "서명이 유효하지 않아 송금하지 않았다" is a resend, not a problem for the person (paid ones still go by PAID)
rep(r"(sig_problem and re.search(r'환불|반품|고장|정산|입금|송금',s))", r"(sig_problem and re.search(r'환불|반품|고장',s))")

# (3c) a series name the customer said (그린티, 하이브리드, 클라우드백 ...) picks that product
rep(" if len(U)!=len(d['units']):raise ValueError()\n",
    " if len(U)!=len(d['units']):raise ValueError()\n sh='' if code else series(U,s,r)\n if sh:q=sh\n")
rep("  chosen=select_item(U,s,scope,p['adjustable']['inquiry_min_retail'],t,wanted,norm,code)\n",
    "  chosen={sh} if sh else select_item(U,s,scope,p['adjustable']['inquiry_min_retail'],t,wanted,norm,code,r)\n")

# (3b) an item word matches the product's own item, the last item word in its name ("컴퓨터 … 의자" is a chair)
rep("def select_item(U,s,scope,min_price,t,kind,norm,code):", "def select_item(U,s,scope,min_price,t,kind,norm,code,R0=None):")
rep("(not kind or kind in title)", "(not kind or (head(R0,title)==kind if R0 else kind in title))")
rep("else (not q or q==u['sku'].casefold() or not code and q in u['name'].casefold()))",
    "else (not q or q==u['sku'].casefold() or not code and (head(r,u['name'])==q if q in r['words'] else q in u['name'].casefold())))")

# (1) "298L이나 122L": when no product has every size word, offer those that have any of them
rep(" def match(u):return scope(u)", " def match(u,anyt=False):return scope(u)")
rep("and all(norm(v) in norm(u['name']) for v in terms)\n def send", "and (any if anyt else all)(norm(v) in norm(u['name']) for v in terms)\n def send")
rep(" if not A:\n  add('inquiries'",
    " if not A and len(terms)>1:\n"
    "  for uid,u in U.items():\n"
    "   if uid in L or quote and uid!=quote[0] or u['grade'] not in ('A','B','C') or not match(u,True):continue\n"
    "   n=price(u,p,t,z,b)\n"
    "   if n:A.setdefault(u['sku'],(u,n))\n"
    "   elif b and (n0:=price(u,p,t,0,None)):below=below or (u,n0)\n"
    " if not A:\n  add('inquiries'")

# (4) "결제서 다시" with a product in hand issues a new checkout instead of "not found"
rep(" if again:return out('이 대화에서 유효한 결제서를 찾지 못했습니다. 구매하실 품목을 알려 주세요.')",
    " if again and not (q or code):return out('이 대화에서 유효한 결제서를 찾지 못했습니다. 구매하실 품목을 알려 주세요.')\n"
    " if again and not blocked:buy=True")

# (2d) the checkout reply carries the public wallet address when the customer asked for it
rep(r" def send(u,n,j,retry=False):return respond(label(u,n)+'\n'+(F+r['faq_invoice'] if F else M['invoice_retry' if retry else 'invoice'])+'\n'+BRAND,True,j)",
    r" def send(u,n,j,retry=False):return respond(label(u,n)+'\n'+(F+r['faq_invoice'] if F else M['invoice_retry' if retry else 'invoice'])+('\nKiro Select 가게 지갑 주소: '+SHOP_WALLET if wallet_q else '')+'\n'+BRAND,True,j)")

# (5b) "결제하지 않았습니다" in a signature complaint is not a refusal to buy
rep(" blocked=bool(h('negative') or re.search(STOP,s))", " blocked=bool(h('negative') and not sig_problem or re.search(STOP,s))")

# (1b) a buy message naming two sizes or models ("298L나 122L 중") gets the matching products offered, not "no stock"
rep("""   if len(chosen)!=1:
    if chosen or code:return respond(F+M['one'])
    w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return respond(F+M['unavailable'].format(window=v),True)
   q=chosen.pop();o=q if m.get('offer')==q else None;b=direct or (m.get('budget') if o else None)
   terms=re.findall(r['patterns']['constraints'],s) or (m.get('terms',[]) if o else [])
""", """   if len(chosen)!=1 and (chosen or code):return respond(F+M['one'])
   if not chosen and len(terms)<2:
    w=d['restock'];v=M['window_open'] if w['open'] else time.strftime('%m/%d %H:%M KST',time.gmtime(w['opens_at']+32400));return respond(F+M['unavailable'].format(window=v),True)
   if chosen:
    q=chosen.pop();o=q if m.get('offer')==q else None;b=direct or (m.get('budget') if o else None)
    terms=re.findall(r['patterns']['constraints'],s) or (m.get('terms',[]) if o else [])
   else:buy=False
""")

# (2e) a resend in the same conversation also carries the address when it was asked for
rep(r" return respond(label(u,pp['price'])+'\n'+(F+r['faq_invoice'] if F else M['invoice_retry'])+'\n'+BRAND,True,j)",
    r" return respond(label(u,pp['price'])+'\n'+(F+r['faq_invoice'] if F else M['invoice_retry'])+('\nKiro Select 가게 지갑 주소: '+SHOP_WALLET if wallet_q else '')+'\n'+BRAND,True,j)")

# (3e) 가스레인지 is not ours either ("전자레인지 말고 가스레인지")
rep("MISS=r'세탁기|다리미|", "MISS=r'세탁기|가스레인지|다리미|")

# (6) a budget under our floor still shows what we can sell at (a quoted rival price is no reason to show nothing)
rep("  elif b and price(u,p,t,0,None):below=True\n if not A", "  elif b and (n0:=price(u,p,t,0,None)):below=below or (u,n0)\n if not A")
rep("  if below:return respond(F+'그 예산으로는 어렵습니다.')",
    "  if below:return respond(F+'그 예산으로는 어렵습니다. 지금 드릴 수 있는 값은 이렇습니다.\\n'+label(*below))")

compile(src, "v17", "exec")
(HERE / "shop_response.v17.py").write_text(src, encoding="utf-8", newline="\n")
print("v17 chars", len(src))
