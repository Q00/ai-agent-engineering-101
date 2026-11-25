def test(run,kit):
 r=run({'data':{'sku':'OTHER'}},kit)
 assert r['state']=='completed' and '없습니다' in r['reply']
 assert run({'text':'기타 문의'},kit)=={'defer':True}