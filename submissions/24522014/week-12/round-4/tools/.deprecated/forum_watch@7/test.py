def test(run, kit):
 r=run({'op':'look','test_state':{'last_id':1,'seen':[],'replied':{}}},kit)
 assert r.get('reason')=='ids_required', r
 r=run({'op':'look','key':'7323','test_state':{'last_id':1,'seen':[],'replied':{}},'test_pages':{'7323':[{'id':7323,'author':'x','text':'kcwarni 좋아요'}]}},kit)
 assert [x['id'] for x in r['posts']]==[7323], r
 r=run({'op':'look','ids':[7180],'test_state':{'last_id':1,'seen':[],'replied':{}},'test_pages':{'7180':[{'id':7180,'author':'y','text':'kcwarni 무동치미 확인 부탁'}]}},kit)
 assert [x['id'] for x in r['posts']]==[7180], r
 return True
