import json,time,re,datetime,httpx

def run(args,kit):
 def need(msg,data=None):
  out={'reply':msg,'state':'input_required'}
  if data is not None: out['data']=data
  return out
 if not isinstance(args,dict): return need('요청 형식을 확인해 주세요.')
 if args.get('publish') is True:
  card={'name':'Raksmey A2A Shop','description':'Shopping assistance; availability and prices require confirmation.','version':'3.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shopping_assistance','name':'Shopping assistance','description':'Product enquiries and availability checks','tags':['shopping']}]}
  with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
  return {'published':True}
 data=args.get('data') or {}; text=args.get('text','')
 if not isinstance(data,dict) or not isinstance(text,str): return need('요청 형식을 확인해 주세요.')
 q=data.get('quantity',data.get('qty'))
 if q is None:
  m=re.findall(r'(?<![\w])([1-9][0-9]*)\s*(?:개|개입|units?\b|items?\b|pcs?\b)',text,re.I)
  if len(m)==1: q=int(m[0])
 if isinstance(q,bool) or not isinstance(q,int) or q<1: return need('필요 수량을 1 이상의 정수로 알려 주세요.')
 product=data.get('sku',data.get('product')); allowed=data.get('acceptable')
 if product is not None and (not isinstance(product,str) or not product.strip()): return need('상품명 또는 SKU를 확인해 주세요.')
 if allowed is not None and (not isinstance(allowed,list) or not allowed or any(not isinstance(x,str) or not x.strip() for x in allowed)): return need('허용 SKU 목록을 확인해 주세요.')
 try:
  c=httpx.get(kit.market+'/api/catalog',timeout=6); c.raise_for_status(); cat=c.json(); cat=cat.get('catalog',cat.get('items')) if isinstance(cat,dict) else cat
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=6); r.raise_for_status(); body=r.json(); units=body.get('units')
  if not isinstance(cat,list) or not isinstance(units,list): raise ValueError('invalid response')
  counts={}; seen=set(); now=time.time()
  for u in units:
   if not isinstance(u,dict) or not isinstance(u.get('sku'),str) or not u['sku'] or not isinstance(u.get('unit'),str) or not u['unit'] or u['unit'] in seen: raise ValueError('invalid unit')
   seen.add(u['unit']); e=u.get('expires_at')
   if e is not None:
    if isinstance(e,bool): raise ValueError('invalid expiry')
    try: expiry=float(e)
    except (TypeError,ValueError):
     if not isinstance(e,str): raise ValueError('invalid expiry')
     dt=datetime.datetime.fromisoformat(e.replace('Z','+00:00'))
     if dt.tzinfo is None: raise ValueError('timezone required')
     expiry=dt.timestamp()
    if not __import__('math').isfinite(expiry): raise ValueError('invalid expiry')
    if expiry<=now: continue
   elif u.get('kind')!='goods': raise ValueError('missing expiry')
   counts[u['sku'].casefold()]=counts.get(u['sku'].casefold(),0)+1
 except Exception: return need('현재 카탈로그 또는 보유 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.')
 if allowed is not None:
  ws={x.strip().casefold() for x in allowed}; cand=[x for x in cat if isinstance(x,dict) and isinstance(x.get('sku'),str) and x['sku'].casefold() in ws]
 elif product:
  p=product.strip().casefold(); cand=[x for x in cat if isinstance(x,dict) and isinstance(x.get('sku'),str) and (p==x['sku'].casefold() or p==str(x.get('name','')).casefold())]
 else:
  p=text.casefold(); cand=[x for x in cat if isinstance(x,dict) and isinstance(x.get('sku'),str) and (x['sku'].casefold() in p or (isinstance(x.get('name'),str) and bool(x['name']) and x['name'].casefold() in p))]
 if not cand: return need('확인된 카탈로그에서 상품을 찾지 못했습니다. SKU 또는 상품명을 알려 주세요.')
 if allowed is None and len(cand)!=1: return need('일치하는 상품이 여러 개입니다. 정확한 SKU를 알려 주세요.')
 items=[{'sku':x['sku'],'name':x.get('name',''),'available_units':counts.get(x['sku'].casefold(),0)} for x in cand]
 if not any(x['available_units']>=q for x in items): return need('요청 수량을 충족하는 미만료 보유 재고가 없습니다. 판매가는 확인되지 않았습니다.',{'items':items,'requested_quantity':q})
 return need('요청 수량을 충족하는 미만료 보유 재고가 확인되었습니다. 판매가는 아직 확정되지 않았습니다.',{'items':[x for x in items if x['available_units']>=q],'requested_quantity':q})
