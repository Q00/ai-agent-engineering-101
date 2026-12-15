def test(run, kit):
 st={'last_id':2900,'seen':[2226,2192],'replied':{}}
 r=run({'op':'send_fixed','key':'2226c','test_state':st,'test_last':{'last_time':0}},kit)
 assert r.get('ok') and r.get('test') and r.get('post')==2226, r
 r=run({'op':'send_fixed','key':'9999','test_state':st,'test_last':{}},kit)
 assert r.get('reason')=='bad_key', r
 r=run({'op':'send_fixed','key':'1526','test_state':st,'test_last':{'last_time':0}},kit)
 assert r.get('reason')=='not_seen', r
 r=run({'op':'send_fixed','key':'2192','test_state':st,'test_last':{'last_time':1e12}},kit)
 assert r.get('wait'), r
 r=run({'op':'send_fixed','key':'2192','test_state':{'last_id':2900,'seen':[2192],'replied':{'2192':{'status':'sent'}}},'test_last':{}},kit)
 assert r.get('reason')=='already_replied', r
 r=run({'op':'send_fixed','key':'2226c','test_state':{'last_id':2900,'seen':[2226],'replied':{'2226c':{'status':'failed','time':0}}},'test_last':{'last_time':0}},kit)
 assert r.get('ok') and r.get('test'), r
 r=run({'op':'send_fixed','key':'2226c','test_state':{'last_id':2900,'seen':[2226],'replied':{'2226c':{'status':'sending','time':1e12}}},'test_last':{'last_time':0}},kit)
 assert r.get('reason')=='already_replied', r
 pg=[{'id':3001+i,'author':'x','text':'kcwarni 계속 좋아요'} for i in range(12)]
 r=run({'op':'check','test_state':{'last_id':3000,'seen':[],'replied':{}},'test_pages':[pg]},kit)
 assert len(r['posts'])==10, r
 r=run({'op':'reply','post':2226,'text':'x'*20,'test_state':st},kit)
 assert r.get('reason')=='bad_op', r
 return True
