import time,os,httpx
def test(run,kit):
 assert kit.testing
 def no(*a,**k): raise AssertionError('network in test')
 old=(httpx.get,httpx.post)
 httpx.get=no; httpx.post=no
 def snap():
  o={}
  for p in ('forum_watch.json','forum_last.json'):
   if os.path.exists(p):
    with open(p,encoding='utf-8') as f: o[p]=f.read()
  return o
 before=snap()
 try:
  ps=[{'id':2901,'author':'kcwarni-mart','text':'[kcwarni-mart] 환불','time':1795616083},{'id':2902,'author':'a','text':'다른 가게 주의'},{'id':2903,'author':'b','text':'kcwarni-mart 잘 샀어요'},{'id':2904,'author':'c','text':'kcwarni-mart 안내가 찜찜해요','time':1795616083}]
  r=run({'op':'check','test_pages':[ps]},kit)
  assert [x['id'] for x in r['posts']]==[2904,2903],r
  assert r['posts'][0]['negative'] and r['posts'][0]['words']==['찜찜']
  assert not r['posts'][1]['negative'] and r['last_id']==2904 and r['complete']
  assert r['posts'][0]['time']=='11/25 23:14:43',r
  full=[{'id':3000+i,'author':'a','text':'x'} for i in range(100)]
  r=run({'op':'check','test_pages':[full,[{'id':3100,'author':'b','text':'kcwarni 의심'+'가'*500}]]},kit)
  assert r['read']==101 and r['negative']==1 and len(r['posts'][0]['text'])==400
  many=[{'id':4000+i,'author':'a','text':'kcwarni'} for i in range(12)]
  r=run({'op':'check','test_pages':[many]},kit)
  assert len(r['posts'])==10 and r['more']==2
  def rep(text,post=2904,replied=None,last=0):
   return run({'op':'reply','post':post,'text':text,'test_state':{'seen':[2904],'replied':replied or {}},'test_last':{'last_time':last}},kit)
  ok='안내 문구를 고쳤습니다. 알려 주셔서 고맙습니다.'
  assert rep(ok)['ok']
  assert rep('가'*240)['ok']
  assert rep('가'*241)['reason']=='length'
  assert rep('짧다')['reason']=='length'
  assert rep(ok,replied={'2904':{'time':1}})['reason']=='already_replied'
  assert rep(ok,post=9999)['reason']=='not_seen'
  assert rep('바로 환불해 드리겠습니다. 죄송합니다')['reason']=='banned'
  w=rep(ok,last=time.time()-100)
  assert not w['ok'] and 0<w['wait']<=201
  assert run({'op':'x'},kit)['reason']=='bad_op'
  assert snap()==before
 finally:
  httpx.get,httpx.post=old
