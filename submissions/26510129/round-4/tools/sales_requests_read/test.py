def test(run,kit):
 assert run({'save_fixture':True},kit)['saved']==42
 now=20000
 rows=[{'at':19999,'word':'우유','from':'a'},{'at':19998,'word':'우유','from':'a'},{'at':19997,'word':'우유','from':'b'},{'at':19996,'word':'우유','from':'owner-test-1'},{'at':9000,'word':'우유','from':'c'},{'at':19990,'word':'두부','from':'b'},{'at':19995,'word':None,'text':'가'*50,'from':'a'}]
 r=run({'fixture':{'now':now,'rows':rows}},kit);assert r['unmet_requests'][0]=={'word':'우유','건수':3,'서로 다른 손님 수':2,'마지막 시각':19999.0};assert r['unmet_unknown']==['가'*40]
 assert run({'sealed_fixture':[{'data':{'amount':42}}]},kit)['amount']==42
 assert run({'sealed_fixture':{'payload':{'unit':'u'}}},kit)['unit']=='u'
 assert run({'cursor_fixture':[[1,2],[3,4]]},kit)['last_seq']==4
 r=run({},kit);assert 'matches' in r and 'unmet_requests' in r and r['new_logged']==0
