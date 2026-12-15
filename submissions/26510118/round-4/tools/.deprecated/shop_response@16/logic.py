from pathlib import Path
from hashlib import sha256
src=Path('data/response_v13_logic.py').read_bytes()
if sha256(src).hexdigest()!='9a8e7ddb703abcf13ead1cf1f00f3a72d09fdd31154fd6be7aa2edfea27acf31':raise ValueError('archive mismatch')
exec(compile(src,'<v13>','exec'),globals())
SIGN_ERR=r'(?:서명|\bsignature\b).{0,35}(?:오류|실패|유효하지\s*않|(?:확인|검증).{0,6}(?:안\s*되|안\s*됩|않|못|불가)|invalid|failed|failure|mismatch)|(?:invalid|failed|failure).{0,25}\bsignature\b'
DESK_SKUS=frozenset(('g02a83f63','g1f5b4f3b','g872a6c14','g0a6afe01'))
CHAIR_PHRASE=r'책상\s*의자'
DESK_ONLY=r'책상\s*(?:자체|만|을?\s*교체)|의자(?:는|가|를)?\s*(?:말고|필요\s*없|아니)'
s=patched()
def change(a,b):
 global s
 if s.count(a)!=1:raise ValueError('response anchor mismatch: '+a)
 s=s.replace(a,b,1)
change(" if h('report') or h('broken')"," sig_problem=bool(re.search(SIGN_ERR,s,re.I))\n again=again or sig_problem\n if (h('report') and not sig_problem) or (sig_problem and re.search(r'환불|반품|고장|정산|입금|송금',s)) or h('broken')")
change(' detail=bool'," chair_named=bool(re.search(CHAIR_PHRASE,s));desk_now=bool(not codes and '책상' in s and (re.search(DESK_ONLY,s) or not chair_named and q in (None,'','책상','의자')))\n if not codes and (desk_now or chair_named):q='책상' if desk_now else '의자'\n detail=bool")
change(" direct=b;q=code or (o if", " if desk_now and o and o not in DESK_SKUS:o=None\n direct=b;q=code or (o if")
change("and (not q or q==u['sku'].casefold() or not code and q in u['name'].casefold())", "and ((u['sku'].casefold() in DESK_SKUS) if not code and (desk_now or q=='책상') else (not q or q==u['sku'].casefold() or not code and q in u['name'].casefold()))")
exec(compile(s,'<v15>','exec'),globals());legacy_decide=decide
SHOP_WALLET='0x2df8766BaC5cB2f82e7AA90553902C67a7e2080B'
WALLET_Q=r'지갑\s*주소(?:만|를|가|는|도)?\s*(?:알려|보내|주세요|부탁|확인|어디|뭔|무엇|맞|인가요|[?？]|$)'
FOLLOW=r'(?:이|그|해당)\s*[^.!?\n]{1,40}(?:보증|배송|설치|상태|모델|용량|가격|등급)|결제서.{0,25}(?:받았|확인|있는데)|(?:조건|가격).{0,18}(?:괜찮|동의|확인했)|(?:구매|결제)\s*(?:하려|진행하려|하면|해도|방법|금액)'
ALERT=r'환불|반품|고장\s*(?:났|입니다)|(?:입금|송금|정산|결제).{0,12}(?:오류|실패|잘못|안 됐)|(?:지갑|주소).{0,16}(?:바꿔|변경|교체|다른)'
change("h=lambda v:re.search(r['patterns'][v],s)","h=lambda v:re.search(r['patterns'][v],re.sub(r'김치\\s*냉장고','냉장고',s) if v=='scope' else s)")
change(' if re.search(PAID,s):return report()',r''' if re.search(PAID,s):return report()
 if re.search(WALLET_Q,s) and not re.search(ALERT,s) and not h('report'):
  if k.address('shop').casefold()!=SHOP_WALLET.casefold():return out('지금은 가게 지갑 주소를 확인할 수 없습니다.')
  return out('Kiro Select 가게 지갑 주소: '+SHOP_WALLET,True)
 follow=bool(re.search(FOLLOW,s) and not re.search(ALERT,s))''')
change("or i=='problem' and not (detail", "or i=='problem' and not (follow or detail")
change(' if not (q or again or buy):',' if not (q or again or buy or follow):')
change(' if (buy or again) and not blocked:\n  chosen=select_item',r''' if follow and not blocked and not mixed and not again and i!='haggle':
  owned=[];sent=norm(s);actual=re.sub(r'김치\s*냉장고','냉장고',s)
  named=[w for w in r['words'] if w in actual or w=='김치냉장고' and w in sent]
  named=[w for w in named if not any(w!=v and w in v for v in named)]
  explicit_terms=re.findall(r['patterns']['constraints'],s)
  for uid,l in L.items():
   if l.get('key')!=key or l['expires_at']<=t:continue
   u=U.get(uid);pp=l.get('p');j=l.get('j')
   if not u or not isinstance(pp,dict) or not j or not scope(u) or (u.get('expires_at') or t+1)<=t:continue
   title=u['name'].casefold();sku=u['sku'].casefold();n=pp.get('price')
   if (uid,u['sku'],'A',72,True)!=(pp.get('unit'),pp.get('item'),pp.get('claim'),pp.get('warranty_hours'),pp.get('private')) or u['grade']!='A':continue
   if type(n)!=int or not 0<n<=u['list_price'] or direct and n>direct:continue
   if code and code!=sku or desk_now and sku not in DESK_SKUS or chair_named and '의자' not in title:continue
   if any(norm(w) not in norm(title) and not (w=='책상' and sku in DESK_SKUS) for w in named):continue
   if '김치냉장고' in sent and '김치냉장고' not in norm(title):continue
   if not all(a<=b for a,b in zip(refs(s),refs(title))) or not all(norm(v) in norm(title) for v in explicit_terms):continue
   owned.append((u,pp,j))
  if len(owned)>1:return respond(F+M['one'])
  if owned:
   u,pp,j=owned[0]
   if not verify(c,k,j,pp):log(r,'log_retry');return out(M['jwt_error'])
   return respond(label(u,pp['price'])+'\n'+(F+r['faq_invoice'] if F else M['invoice_retry'])+'\n'+BRAND,True,j)
 if (buy or again) and not blocked:
  chosen=select_item''')
exec(compile(s,'<follow-up>','exec'),globals())
def run(args,kit):return _core(args,kit)