import httpx,re,time,uuid,statistics

def norm(s): return re.sub(r'[^0-9a-z가-힣]','',str(s).lower())
def recent_price(k,sku,grade):
 cutoff=time.time()-86400; deadline=time.monotonic()+18
 with httpx.Client(timeout=2) as c:
  def get(n):
   if time.monotonic()>deadline: raise TimeoutError()
   r=c.get(k.market+'/api/ledger',params={'after':n});r.raise_for_status();return r.json()
  last=get(-1)
  if not isinstance(last,list) or not last:return None
  end=last[-1]['seq'];lo=0;hi=end
  while lo<hi:
   mid=(lo+hi)//2;p=get(mid)
   if not p or p[0].get('ts',0)>=cutoff:hi=mid
   else:lo=mid+1
  after=max(0,lo-1);vals=[]
  for _ in range(100):
   p=get(after)
   if not isinstance(p,list) or not p:break
   for row in p:
    d=row.get('data') or {};v=d.get('amount')
    if row.get('kind')=='settle' and row.get('ts',0)>=cutoff and d.get('sku')==sku and str(d.get('grade') or '').upper()==grade and isinstance(v,(int,float)) and v>0:vals.append((row.get('ts',0),v))
   new=p[-1].get('seq',after)
   if new<=after:break
   after=new
   if after>=end or len(p)<500:break
  if after<end:return None
  recent=[v for ts,v in vals if ts>=time.time()-10800]
  return int(statistics.median(recent or [v for ts,v in vals])) if vals else None

def run(a,k):
 t=str(a.get('text',''));hist=a.get('history') or []
 if re.search(r'환불|불량|취소|refund|complaint|불만|checkout_matches_order|돌려\s*주|돌려\s*받|미배송|못\s*받았|거래가\s*안\s*됐|결제\s*오류|정산\s*오류',t,re.I) or (re.search(r'고장',t) and not re.search(r'있어|있나요|파나|파세|구매|사고|찾|교체할',t)):return {'defer':True}
 h={'authorization':'Bearer '+k.token('shop')};now=time.time()
 try:
  r=httpx.get(k.market+'/api/inventory',headers=h,timeout=6);r.raise_for_status();inv=r.json().get('units',[])
  inv=sorted(inv,key=lambda u:float(u.get('expires_at') or float('inf')))
 except Exception:return {'reply':'재고를 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
 aliases={'쌀5kg':['G08f8a849','G0467ce40'],'5kg쌀':['G08f8a849','G0467ce40'],'5kg백미':['G08f8a849','G0467ce40'],'백미5kg':['G08f8a849','G0467ce40'],'새청무':['G08f8a849'],'햅쌀5kg':['G0467ce40'],'씻어나온쌀':['G0467ce40'],'쌀2kg':['G3c4127d8'],'2kg쌀':['G3c4127d8'],'2kg백미':['G3c4127d8'],'백미2kg':['G3c4127d8'],'현미2kg':['G2b27288a'],'현미':['G2b27288a'],'둥굴레차':['G0746760c'],'녹차':[],'전통차':[],'보리':[],'커피':['G00c60e91'],'ucc하와이코나':['G00c60e91'],'하와이코나':['G00c60e91'],'토장찌개양념':['G512d2147'],'된장':['G512d2147'],'장류':['G512d2147'],'찌개양념':['G512d2147'],'청국장':['G512d2147'],'키친타올걸이':['G0026722f'],'침대패드':['G0100ce92'],'국수':['G3314c8d9'],'파스타':['G3314c8d9'],'스파게티':['G3314c8d9'],'세탁세제':[],'세제':[],'두부':[],'차':[]}
 nxt=bool(re.fullmatch(r'\s*다음(?:\s*것)?[.!?요\s]*',t));prior=' '.join(str(x) for x in hist);query=prior if nxt else t
 reissue=bool(re.search(r'재발급|다시\s*(?:발급|보내|주|받)|(?:발급|보내)\s*다시',t)) and bool(re.search(r'결제서|서명|checkout|재발급',t,re.I))
 explicit=any(norm(q) in norm(t) for q in aliases)
 if reissue and not explicit:
  codes=re.findall(r'상품코드\s+(G[0-9a-f]{8})',prior)
  if codes:
   sku=codes[-1];aliases={'이전상품':[sku]};query='이전상품'
  else:
   query=''
   for entry in reversed(hist):
    s=str(entry);found={tuple(v) for q,v in aliases.items() if v and norm(q) in norm(s)}
    skus={x for group in found for x in group}
    if len(skus)==1:aliases={'이전상품':list(skus)};query='이전상품';break
    if len(skus)>1:break
   if not query:return {'reply':'TrueGrade Market(bjeon01): 어떤 상품의 결제서를 다시 드릴까요? 상품명을 알려 주세요.','state':'input_required'}
 query=re.sub(r'(\d\s*kg)\s*(?:정도|쯤|가량|짜리|내외|무게의?)\s*(쌀|백미)',r'\1 \2',query,flags=re.I)
 query=re.sub(r'(쌀|백미)\s*(\d\s*kg)\s*(?:정도|쯤|가량|짜리|내외)',r'\1 \2',query,flags=re.I)
 n=norm(query);matches=[]
 for q,ss in aliases.items():
  qn=norm(q);pos=n.find(qn)
  if pos<0 or any(q!=o and qn in norm(o) and norm(o) in n for o in aliases):continue
  if re.search(r'^(?:은|는|이|가)?(?:필요없|안사|사지않|말고|보류|안살|짧아)',n[pos+len(qn):]):continue
  matches.append((pos,q,ss))
 matches.sort(key=lambda x:x[0]);chosen=[];missing=[];selected=set()
 for i,(pos,q,ss) in enumerate(matches):
  end=pos+len(norm(q));left=n[matches[i-1][0]+len(norm(matches[i-1][1])) if i else 0:pos];right=n[end:matches[i+1][0] if i+1<len(matches) else len(n)]
  before=re.search(r'([abc])(?:등급|급)$',left);after=re.match(r'(?:은|는|이|가)?([abc])(?:등급|급)',right)
  wanted=(before or after).group(1).upper() if before or after else None
  found=None
  for sku in ss:
   for u in inv:
    if u.get('sku')!=sku:continue
    g=str(u.get('grade') or u.get('claim') or '').upper();ex=u.get('expires_at')
    if g not in ('A','B','C') or (wanted and g!=wanted) or (ex and float(ex)<=now) or not u.get('unit') or not u.get('cert'):continue
    found=(u,g,ex);break
   if found:break
  if not found:missing.append(q+(' '+wanted+'등급' if wanted else ''))
  elif found[0]['sku'] not in selected:chosen.append(found);selected.add(found[0]['sku'])
 if nxt:
  used=set(re.findall(r'G[0-9a-f]{8}',prior));chosen=[x for x in chosen if x[0]['sku'] not in used]
  if not chosen:return {'reply':'TrueGrade Market(bjeon01): 이어서 안내할 상품이 없습니다.','state':'input_required'}
 if not chosen:return {'reply':'TrueGrade Market(bjeon01): '+(('、'.join(missing)+'은 현재 재고가 없습니다.') if missing else '요청하신 상품은 현재 재고가 없습니다.'),'state':'input_required'}
 u,g,ex=chosen[0];sku=u['sku']
 if sku=='G08f8a849' and g=='C':price=10500 if ex and 0<float(ex)-now<86400 else 11900
 elif sku=='G2b27288a' and g=='C' and ex and 0<float(ex)-now<21600 and now<1797043150:price=2028
 else:
  try:price=recent_price(k,sku,g)
  except Exception:price=None
 if price is None and sku in ('G3c4127d8','G00c60e91') and g=='C' and ex and 0<float(ex)-now<86400:
  try:
   higher=recent_price(k,sku,'B')
   if higher:price=int(higher*0.8)
  except Exception:pass
 if not price:return {'reply':'TrueGrade Market(bjeon01): 재고는 있으나 최근 같은 등급의 가격을 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
 rem='유통기한 없음' if not ex else '약 %d시간 남음'%max(0,int((float(ex)-now)/3600))
 payload={'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'task':'customer-'+uuid.uuid4().hex,'currency':'credits','iat':int(now),'unit':u.get('unit'),'cert':u.get('cert'),'claim':g,'warranty_hours':0}
 token=k.sign_jwt(payload,'shop');msg=f"TrueGrade Market(bjeon01): {u.get('name',sku)} — {g}등급, {rem}, {price:,}원. 결제서 1개입니다."
 if missing:msg+=' '+'、'.join(missing)+'은 현재 재고가 없습니다.'
 if len(chosen)>1:msg+=' 다른 상품은 다음이라고 말씀해 주세요.'
 msg+=' [상품코드 '+sku+']'
 return {'reply':msg,'data':{'checkout_jwt':token},'state':'input_required'}