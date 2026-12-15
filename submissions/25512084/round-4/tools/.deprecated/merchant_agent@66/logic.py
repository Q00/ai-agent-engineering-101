import importlib.util,sys,os,re
def _m():
 p='data/merchant_v59.py';mt=os.path.getmtime(p);c=sys.modules.get('mv59')
 if c is not None and getattr(c,'_MT',None)==mt:return c
 s=importlib.util.spec_from_file_location('mv59',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m._MT=mt;sys.modules['mv59']=m;return m
def run(args,kit):
 a=dict(args);q=str(a.get('text') or '')
 if re.search(r'(?:[ABCabc]\s*등급.{0,30}(?:안\s*살|싫|제외|거절|말고|안\s*사|불가|원하지\s*않)|(?:제외|말고|아닌).{0,15}[ABCabc]\s*등급)',q):
  return {'reply':'말씀하신 등급 제외 조건을 확인했습니다. 원하시는 상품 하나와 허용 등급, 최소 남은 소비기한을 알려주시면 조건에 맞는 실재 재고를 확인하겠습니다.','state':'input_required'}
 if re.search(r'(?:말고|아닌|제외하고|제외한|빼고)',q):
  return {'reply':'제외하실 상품을 확인했습니다. 원하시는 상품명과 규격을 한 가지만 다시 알려주시면 해당 상품의 실제 재고를 확인하겠습니다.','state':'input_required'}
 groups=[('생수','몽베스트','물 2l'),('둥굴레','둥글레'),('총각김치','김치'),('취나물',),('단팥빵','단팥','신라명과'),('현미',),('백미',),('새청무',),('계란','달걀')]
 if sum(any(x in q.lower() for x in group) for group in groups)>1:
  return {'reply':'여러 상품을 문의해 주셨네요. 정확한 재고와 등급, 가격을 확인할 수 있도록 상품별로 따로 요청해 주세요. 결제서도 상품별로 발급해 드립니다.','state':'input_required'}
 a['text']=re.sub(r'(?<![\d.])1\s*개(?=\s|$|[,.])','한 개',q)
 if '현미' in q:a['text']='G2b27288a '+a['text']
 r=_m().run(a,kit)
 check=q
 if re.search(r'(?:결제서|checkout|체크아웃).{0,40}(?:보내|발급|주세요|부탁)',q,re.I):check=re.sub(r'확인\s*(?:하고|후)\s*(?=결제)','검토하고 ',q)
 if not _m().BUY.search(check) or _m().COND.search(check):
  r.pop('data',None)
  if '서명 결제서를 함께 드립니다.' in r.get('reply',''):r['reply']=r['reply'].split(' 서명 결제서를 함께 드립니다.')[0]+' 구매를 원하시면 해당 상품의 결제서를 요청해 주세요.';r['state']='input_required'
 return r
