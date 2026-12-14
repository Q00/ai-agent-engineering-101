import datetime,json,math,re,time,httpx,sys

def run(args,kit):
 try: sys.__stdout__.reconfigure(encoding='utf-8')
 except (AttributeError,ValueError,OSError): pass
 def ask(msg,data=None):
  r={'reply':msg,'state':'input_required'}
  if data is not None:r['data']=data
  return r
 if not isinstance(args,dict):return ask('요청 형식을 확인해 주세요.')
 if args.get('publish') is True:
  card={'name':'Raksmey A2A Shop','description':'인증된 상점 보유 재고를 확인하여 정확한 상품과 가용 수량을 안내하는 신뢰할 수 있는 쇼핑 도우미입니다. 가격은 별도 확인이 필요하며 한국어와 영어를 지원합니다.','version':'3.1.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shopping_assistance','name':'상품 및 재고 안내','description':'공식 카탈로그 상품과 인증된 보유 재고의 가용 수량을 확인합니다.','tags':['쇼핑','재고','shopping']}]}
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
  return {'published':True}
 text=args.get('text','');d=args.get('data') or {}
 if not isinstance(text,str) or not isinstance(d,dict):return ask('요청 형식을 확인해 주세요.')
 en=not re.search('[가-힣]',text) and bool(re.search('[a-zA-Z]{2,}',text))
 def msg(ko,eng):return eng if en else ko
 q=d.get('quantity',d.get('qty'))
 if q is None:
  m=re.findall(r'(?<!\w)([1-9][0-9]*)\s*(?:개|units?|items?|pcs?)',text,re.I)
  if len(m)==1:q=int(m[0])
 if isinstance(q,bool) or not isinstance(q,int) or q<1:return ask(msg('필요 수량을 1 이상의 정수로 알려 주세요.','Please provide the quantity as a positive integer.'))
 sku=d.get('sku',d.get('product'));allowed=d.get('acceptable')
 if sku is not None and (not isinstance(sku,str) or not sku.strip()):return ask(msg('상품명 또는 SKU를 확인해 주세요.','Please check the product name or SKU.'))
 if allowed is not None and (not isinstance(allowed,list) or not allowed or any(not isinstance(x,str) or not x.strip() for x in allowed)):return ask(msg('허용 SKU 목록을 확인해 주세요.','Please check the acceptable SKU list.'))
 try:
  a=httpx.get(kit.market+'/api/catalog',timeout=6);a.raise_for_status();cat=a.json();cat=cat.get('catalog',cat.get('items')) if isinstance(cat,dict) else cat
  b=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=6);b.raise_for_status();units=b.json().get('units')
  if not isinstance(cat,list) or not isinstance(units,list):raise ValueError()
  counts={};seen=set();now=time.time()
  for u in units:
   if not isinstance(u,dict) or not isinstance(u.get('unit'),str) or not isinstance(u.get('sku'),str) or not u['unit'] or not u['sku'] or u['unit'] in seen:raise ValueError()
   seen.add(u['unit']);e=u.get('expires_at')
   if e is not None:
    if isinstance(e,bool):raise ValueError()
    try:z=float(e)
    except (TypeError,ValueError):z=datetime.datetime.fromisoformat(e.replace('Z','+00:00')).timestamp()
    if not math.isfinite(z):raise ValueError()
    if z<=now:continue
   elif u.get('kind')!='goods':raise ValueError()
   k=u['sku'].casefold();counts[k]=counts.get(k,0)+1
 except Exception:return ask(msg('현재 카탈로그 또는 보유 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.','Catalog or owned inventory is unavailable. Please try again later.'))
 if allowed is not None:
  s={x.strip().casefold() for x in allowed};items=[x for x in cat if isinstance(x,dict) and isinstance(x.get('sku'),str) and x['sku'].casefold() in s]
 elif sku:
  p=sku.strip().casefold();items=[x for x in cat if isinstance(x,dict) and isinstance(x.get('sku'),str) and (x['sku'].casefold()==p or str(x.get('name','')).casefold()==p)]
 else:
  p=text.casefold();items=[x for x in cat if isinstance(x,dict) and isinstance(x.get('sku'),str) and (x['sku'].casefold() in p or (isinstance(x.get('name'),str) and x.get('name','') and x['name'].casefold() in p))]
 if not items:return ask(msg('확인된 카탈로그에서 상품을 찾지 못했습니다. 정확한 SKU 또는 상품명을 알려 주세요.','No exact catalog product was found. Please provide its exact name or SKU.'))
 if allowed is None and len(items)!=1:return ask(msg('일치하는 상품이 여러 개입니다. 정확한 SKU를 알려 주세요.','Multiple products match. Please provide the exact SKU.'))
 out=[{'sku':x['sku'],'name':x.get('name',''),'available_units':counts.get(x['sku'].casefold(),0)} for x in items]
 if not any(x['available_units']>=q for x in out):return ask(msg('요청 수량을 충족하는 미만료 보유 재고가 없습니다. 판매가는 확인되지 않았습니다.','There is insufficient unexpired owned stock for the requested quantity. The sale price is not confirmed.'),{'items':out,'requested_quantity':q})
 return ask(msg('요청 수량을 충족하는 미만료 보유 재고가 확인되었습니다. 판매가는 아직 확정되지 않았습니다.','Sufficient unexpired owned stock is confirmed. The sale price has not been set.'),{'items':[x for x in out if x['available_units']>=q],'requested_quantity':q})
