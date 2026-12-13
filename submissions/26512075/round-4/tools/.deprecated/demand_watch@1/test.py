from logic import update,report

def test(run,kit):
 records={}; inv={'units':[]}; a={'conversation_id':'one','sku':'S','qty':1,'desired_price':100}
 assert update(records,a,inv,1)['recorded']
 assert not update(records,dict(a,desired_price=101),inv,2)['recorded'] and len(records)==1
 assert records['one\x00S']['desired_price']==101
 assert update(records,dict(a,conversation_id='two'),inv,3)['recorded'] and len(records)==2
 assert not update(records,dict(a,conversation_id='three'),None,4)['recorded'] and len(records)==2
 s={'top':[{'sku':'S','examples':[{'qty':1,'price':88,'seq':1},{'qty':2,'price':90,'seq':2}]}]}
 r=report(records,s)['candidates'][0]; assert r['inquiries']==2 and r['sample_count']==1 and r['desired_prices']==[101,100]
 assert report(records,{})['candidates'][0]['reference_status']=='기준가 미확인'
 assert not update({},a,{'units':[{'unit':'u','sku':'S'}]},1)['recorded']
 assert run({'mode':'record'},kit)['error']=='live_record_disabled_in_test'
