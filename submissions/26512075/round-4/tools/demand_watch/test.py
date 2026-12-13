from logic import update,report

def test(run,kit):
 records={}; inv={'units':[]}; a={'conversation_id':'one','sku':'S','qty':1,'desired_price':100}
 assert update(records,a,inv,1)['recorded']
 assert not update(records,dict(a,desired_price=101),inv,2)['recorded'] and len(records)==1
 assert records['one\x00S']['desired_price']==101
 assert update(records,dict(a,conversation_id='two'),inv,3)['recorded'] and len(records)==2
 assert not update(records,dict(a,conversation_id='three'),None,4)['recorded'] and len(records)==2
 fresh={}; assert not update(fresh,a,None,4)['recorded'] and len(fresh)==0
 partial=update(fresh,dict(a,qty=2),{'units':[{'unit':'u','sku':'S'}]},5)
 assert not partial['recorded'] and partial['reason']=='insufficient_quantity_not_sold_out' and not fresh
 assert not update(fresh,a,{'units':[{'unit':'u','sku':'S'}]},5)['recorded']
 s={'top':[{'sku':'S','examples':[{'qty':1,'price':88,'seq':1},{'qty':2,'price':90,'seq':2},{'qty':1,'price':88,'seq':1}]}]}
 r=report(records,s)['candidates'][0]; assert r['inquiries']==2 and r['sample_count']==1 and r['desired_prices']==[101,100]
 assert report(records,{})['candidates'][0]['reference_status']=='기준가 미확인'
 assert run({'mode':'record'},kit)['error']=='live_record_disabled_in_test'
