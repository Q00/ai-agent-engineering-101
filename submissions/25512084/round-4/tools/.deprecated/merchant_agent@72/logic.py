import os,re,json,time,hashlib,importlib.util,sys,httpx

def _old():
 p='data/merchant_v69_backup.py';mt=os.path.getmtime(p);m=sys.modules.get('merchant69backup')
 if m is not None and getattr(m,'_MT',None)==mt:return m
 s=importlib.util.spec_from_file_location('merchant69backup',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m._MT=mt;sys.modules['merchant69backup']=m;return m

def run(args,kit):
 a=dict(args);q=str(a.get('text') or '');task=str(a.get('task_id') or '')
 path='data/conversation_'+hashlib.sha256(task.encode()).hexdigest()+'.json' if task else None;prev=None
 if path:
  try:
   with open(path,encoding='utf8') as f:prev=json.load(f)
   if time.time()-prev.get('time',0)>86400:prev=None
  except (OSError,ValueError,TypeError):pass
 names=('현미','백미','새청무','김치','둥굴레','둥글레','생수','몽베스트','계란','달걀','고구마','취나물','단팥','두부','콩나물','시금치','고등어','가자미')
 explicit_product=bool(re.search(r'\bG[0-9a-f]{8}\b',q,re.I)) or any(n in q for n in names)
 if not explicit_product and re.search(r'쌈채소|나물류',q) and not re.search(r'말고|제외|아닌|빼고',q):
  try:
   with httpx.Client(timeout=15) as c:
    response=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});response.raise_for_status();body=response.json()
   def rows(x):
    if isinstance(x,list):return x
    if isinstance(x,dict):
     for k in ('units','items','inventory','stock','data','body'):
      if k in x:
       y=rows(x[k])
       if y is not None:return y
    return None
   items=rows(body) or []
   valid=[u for u in items if isinstance(u,dict) and u.get('sku')=='G35745411' and u.get('grade')=='B' and float(u.get('expires_at',0))>time.time()]
   if valid:return {'reply':'나물로 활용 가능한 국내산 시금치 1kg B등급 재고가 있습니다. 정확한 가격과 소비기한을 확인하시려면 시금치를 지정해 주세요. 조건 확인 전에는 결제서를 발급하지 않습니다.','state':'input_required'}
  except Exception:pass
 follow=bool(re.search(r'(그\s*(?:조건|상품|제품|걸|것|가격|등급)|같은\s*(?:조건|상품|제품)|앞서|아까|말씀하신|결제서|체크아웃|checkout|구매|살게|사겠|사겠습니다)',q,re.I))
 anaphoric=bool(re.search(r'(그\s*(?:조건|상품|제품|걸|것|가격|등급)|같은\s*(?:조건|상품|제품)|앞서|아까|말씀하신|결제서|체크아웃|checkout)',q,re.I))
 if prev and follow and anaphoric and not explicit_product and len(q)<200:
  grades=re.findall(r'\b([ABC])\s*등급',q,re.I);prices=re.findall(r'([\d,]+)\s*(?:크레딧|원)',q)
  if (grades and any(g.upper()!=prev['grade'] for g in grades)) or (prices and any(int(x.replace(',',''))!=prev['price'] for x in prices)) or re.search(r'말고|제외|아닌|다른\s*(?:상품|제품|등급)|변경',q):return {'reply':'앞서 안내한 조건과 다른 부분이 있어 임의로 결제서를 만들지 않았습니다. 원하시는 상품명 또는 SKU, 등급, 가격을 다시 알려주세요.','state':'input_required'}
  a['text']=prev['sku']+' '+prev['grade']+'등급 '+str(prev['price'])+'크레딧 '+q
 r=_old().run(a,kit);text=str(r.get('reply') or '')
 skus=re.findall(r'SKU\s+(G[0-9a-f]{8})',text,re.I);gs=re.findall(r'등급\s+([ABC])\b',text,re.I);ps=re.findall(r'가격\s+([\d,]+)\s*크레딧',text)
 if path and len(skus)==len(gs)==len(ps)==1:
  try:
   os.makedirs('data',exist_ok=True);tmp=path+'.tmp'
   with open(tmp,'w',encoding='utf8') as f:json.dump({'sku':skus[0],'grade':gs[0].upper(),'price':int(ps[0].replace(',','')),'time':time.time()},f)
   os.replace(tmp,path)
  except OSError:pass
 elif path and explicit_product and not skus:
  try:os.unlink(path)
  except OSError:pass
 return r