import importlib.util,sys,os,re
def _m():
 p='data/merchant_v59.py';mt=os.path.getmtime(p);c=sys.modules.get('mv59')
 if c is not None and getattr(c,'_MT',None)==mt:return c
 s=importlib.util.spec_from_file_location('mv59',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m._MT=mt;sys.modules['mv59']=m;return m
def run(args,kit):
 a=dict(args);q=str(a.get('text') or '');a['text']=re.sub(r'(?<![\d.])1\s*개(?=\s|$|[,.])','한 개',q)
 if '현미' in q:
  if any(x in q for x in ('백미','새청무')):return {'reply':'현미와 다른 쌀을 각각 따로 요청해 주세요. 상품별로 재고를 확인하겠습니다.','state':'input_required'}
  a['text']='G2b27288a '+a['text']
 r=_m().run(a,kit)
 if not _m().BUY.search(q) or _m().COND.search(q):
  r.pop('data',None)
  if '서명 결제서를 함께 드립니다.' in r.get('reply',''):r['reply']=r['reply'].split(' 서명 결제서를 함께 드립니다.')[0]+' 구매를 원하시면 해당 상품의 결제서를 요청해 주세요.';r['state']='input_required'
 return r
