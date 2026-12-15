import builtins,io,json,time

def test(run,kit):
 now=time.time(); data={'logs/talk.jsonl':[{'ts':now,'from':'손님','text':'쌀 가격 알려주세요 결제서는 필요 없습니다','reply':'상품명을 알려주세요'},{'ts':now-1,'from':None,'text':'자가 진단 결제서','reply':'테스트'},{'ts':now-2,'from':'손님','text':'두부 결제서 부탁합니다','reply':'재고가 없습니다'}], 'logs/customer_activity.jsonl':[{'time':now-100,'task':'old','request':'옛 문의'}]}; old=builtins.open
 def fake(path,*a,**kw):
  if path in data:return io.StringIO(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in data[path]))
  return old(path,*a,**kw)
 builtins.open=fake
 try:r=run({'limit':10},kit)
 finally:builtins.open=old
 assert r['records'][0]['source']=='talk' and 'requested_info_missing_candidate' in r['records'][0]['flags']
 assert r['records'][1]['origin']=='self_test_explicit'
 assert 'checkout_not_observed_candidate' in r['records'][2]['flags'] and r['source_counts']['legacy']==1
