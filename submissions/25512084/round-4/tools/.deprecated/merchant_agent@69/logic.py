import importlib.util,sys,os,re,time

def _m():
 p='data/merchant_v59.py';mt=os.path.getmtime(p);c=sys.modules.get('mv59')
 if c is not None and getattr(c,'_MT',None)==mt:return c
 s=importlib.util.spec_from_file_location('mv59',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m._MT=mt;sys.modules['mv59']=m;return m

def run(args,kit):
 a=dict(args);q=str(a.get('text') or '')
 if re.search(r'(?:[ABCabc]\s*등급.{0,30}(?:안\s*살|싫|제외|거절|말고|안\s*사|불가|원하지\s*않)|(?:제외|말고|아닌).{0,15}[ABCabc]\s*등급)',q):return {'reply':'말씀하신 등급 제외 조건을 확인했습니다. 원하시는 상품 하나와 허용 등급, 최소 남은 소비기한을 알려주시면 조건에 맞는 실재 재고를 확인하겠습니다.','state':'input_required'}
 if re.search(r'(?:말고|아닌|제외하고|제외한|빼고)',q):return {'reply':'제외하실 상품을 확인했습니다. 원하시는 상품명과 규격을 한 가지만 다시 알려주시면 해당 상품의 실제 재고를 확인하겠습니다.','state':'input_required'}
 groups=[('생수','몽베스트','물 2l'),('둥굴레','둥글레'),('총각김치','김치'),('취나물',),('단팥빵','단팥','신라명과'),('현미',),('백미',),('새청무',),('계란','달걀')]
 if sum(any(x in q.lower() for x in group) for group in groups)>1:return {'reply':'여러 상품을 문의해 주셨네요. 정확한 재고와 등급, 가격을 확인할 수 있도록 상품별로 따로 요청해 주세요. 결제서도 상품별로 발급해 드립니다.','state':'input_required'}
 normalized=q
 if re.search(r'(?:결제서|checkout|체크아웃).{0,50}(?:보내|발급|주세요|부탁)',q,re.I):normalized=re.sub(r'(?:결제서|checkout|체크아웃)\s*(?:를|을)?\s*확인\s*(?:하고|후)\s*(?:구매를?\s*)?결정하겠습니다','결제서를 검토하겠습니다',normalized,flags=re.I)
 a['text']=re.sub(r'(?<![\d.])1\s*개(?=\s|$|[,.])','한 개',normalized)
 if '현미' in q:a['text']='G2b27288a '+a['text']
 explicit=re.search(r'(?:등급|grade)\s*[:：]?\s*[ABC]|[ABC]\s*등급',q,re.I)
 if _m().BUY.search(q) and not explicit:
  if re.search(r'[\d,]+\s*(?:크레딧|원)',q):return {'reply':'말씀하신 가격에 해당하는 상품의 등급을 확인해 주세요. 다른 등급으로 임의 변경하지 않고 해당 등급의 재고와 가격을 확인하겠습니다.','state':'input_required'}
  try:
   m=_m()
   with m.httpx.Client(timeout=15) as c:
    cat=m.rows(c.get(kit.market.rstrip('/')+'/api/catalog').json());inv=m.rows(c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}).json())
   cn={str(x.get('sku','')).lower():x for x in cat if isinstance(x,dict)}
   got,_=m.pick(a['text'],inv,cn,time.time())
   if got:
    sku=got[6];grades=sorted({str(u.get('grade','')).upper() for u in inv if str(u.get('sku','')).lower()==sku and float(u.get('expires_at',0))>time.time() and str(u.get('grade','')).upper() in ('A','B','C')})
    if len(grades)>1:return {'reply':'해당 상품은 현재 여러 등급('+', '.join(grades)+')의 재고가 있습니다. 원하시는 등급을 알려주시면 그 등급의 가격과 소비기한을 다시 확인하고 결제서를 발급하겠습니다.','state':'input_required'}
  except Exception:return {'reply':'재고 등급을 확인하지 못했습니다. 원하시는 등급을 알려주시거나 잠시 후 다시 요청해 주세요.','state':'input_required'}
 r=_m().run(a,kit);check=normalized
 if re.search(r'(?:결제서|checkout|체크아웃).{0,40}(?:보내|발급|주세요|부탁)',check,re.I):check=re.sub(r'확인\s*(?:하고|후)\s*(?=결제)','검토하고 ',check)
 if not _m().BUY.search(check) or _m().COND.search(check):
  r.pop('data',None)
  if '서명 결제서를 함께 드립니다.' in r.get('reply',''):r['reply']=r['reply'].split(' 서명 결제서를 함께 드립니다.')[0]+' 구매를 원하시면 해당 상품의 결제서를 요청해 주세요.';r['state']='input_required'
 offered=re.search(r'([\d,]+)\s*(?:크레딧|원)',q);actual=re.search(r'가격\s*([\d,]+)\s*크레딧',r.get('reply',''))
 if offered and actual and int(offered.group(1).replace(',',''))!=int(actual.group(1).replace(',','')) and 'data' in r:return {'reply':'요청하신 가격과 확인된 재고 가격이 달라 결제서를 발급하지 않았습니다. 원하시는 등급과 가격을 다시 확인해 주세요.','state':'input_required'}
 return r
