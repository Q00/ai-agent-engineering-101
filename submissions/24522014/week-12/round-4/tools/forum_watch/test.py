def test(run, kit):
 r=run({'op':'look','test_state':{'last_id':1,'seen':[],'replied':{}}},kit)
 assert r.get('reason')=='ids_required', r
 r=run({'op':'look','key':'7323','test_state':{'last_id':1,'seen':[],'replied':{}},'test_pages':{'7323':[{'id':7323,'author':'x','text':'kcwarni 좋아요'}]}},kit)
 assert [x['id'] for x in r['posts']]==[7323], r
 r=run({'op':'look','ids':[7180],'test_state':{'last_id':1,'seen':[],'replied':{}},'test_pages':{'7180':[{'id':7180,'author':'y','text':'kcwarni 무동치미 확인 부탁'}]}},kit)
 assert [x['id'] for x in r['posts']]==[7180], r
 s={'last_id':1,'seen':[9226],'replied':{}};w='김광연 님, 원장 기록에는 그 연두부가 C등급으로 적혀 있습니다.'
 r=run({'op':'reply','post':9226,'text':w,'test_state':s,'test_last':{}},kit)
 assert r.get('ok') and r.get('post')==9226, r
 assert run({'op':'reply','post':9227,'text':w,'test_state':s,'test_last':{}},kit).get('reason')=='not_seen'
 assert run({'op':'reply','post':9226,'text':'전액 환불해 드리겠습니다. 정말 죄송합니다.','test_state':s,'test_last':{}},kit).get('reason')=='banned'
 n=__import__('time').time()
 r=run({'op':'reply','post':9226,'text':w,'test_state':s,'test_last':{'last_time':n}},kit)
 assert r.get('wait') and r.get('pending'), r
 p=dict(s,pending={'post':9226,'text':w})
 c=run({'op':'check','test_state':p,'test_last':{},'test_pages':[[]]},kit)
 assert c['pending_sent']=={'test':True,'post':9226}, c
 assert run({'op':'check','test_state':p,'test_last':{'last_time':n},'test_pages':[[]]},kit)['pending_sent'] is None
 a={'last_id':1,'seen':[116588],'replied':{}}
 assert run({'op':'check','test_state':a,'test_last':{},'test_pages':[[]]},kit)['pending_sent']=={'test':True,'key':'116588c'}
 assert run({'op':'check','test_state':dict(a,replied={'116588c':{'status':'sent'}}),'test_last':{},'test_pages':[[]]},kit)['pending_sent'] is None
 assert run({'op':'check','test_state':a,'test_last':{'last_time':n},'test_pages':[[]]},kit)['pending_sent'] is None
 assert run({'op':'check','test_state':dict(a,pending={'post':116588,'text':w}),'test_last':{},'test_pages':[[]]},kit)['pending_sent']=={'test':True,'post':116588}
 d=dict(a,replied={'116588c':{'status':'sent'}})
 c=run({'op':'check','test_state':d,'test_last':{},'test_pages':[[]]},kit)
 assert c['pending_sent'] is None and c['auto_post']=={'test':True}, c
 assert run({'op':'check','test_state':d,'test_last':{'last_time':n-1000},'test_pages':[[]]},kit)['auto_post']=={'test':True}
 assert run({'op':'check','test_state':d,'test_last':{'last_time':n-600},'test_pages':[[]]},kit)['auto_post'] is None
 c=run({'op':'check','test_state':dict(d,pending={'post':116588,'text':w}),'test_last':{'last_time':n-1000},'test_pages':[[]]},kit)
 assert c['pending_sent']=={'test':True,'post':116588} and c['auto_post'] is None, c
 c=run({'op':'check','test_state':a,'test_last':{},'test_pages':[[]]},kit)
 assert c['pending_sent']=={'test':True,'key':'116588c'} and c['auto_post'] is None, c
 r=run({'op':'send_fixed','key':'116588c','test_state':a,'test_last':{}},kit)
 assert r.get('ok') and r.get('post')==116588, r
 return True
