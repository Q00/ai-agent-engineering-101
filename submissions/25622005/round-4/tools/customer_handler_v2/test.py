def test(run,kit):
 a=run({'text':'둥굴레차','claimed_from':'regular','task_id':'t1'},kit); b=run({'text':'둥굴레차','claimed_from':'newbie','task_id':'t2'},kit)
 assert a['data']['price']==970 and '3%' in a['reply']; assert b['data']['price']==1000 and '3%' not in b['reply']
 assert a['data']['grade']=='B' and a['data']['cert']['cert_id']=='c1'
 assert a['data']['checkout_jwt'] and b['data']['checkout_jwt']
 assert a['data']['unit']=='u1' and a['data']['sku']=='tea'
 c=run({'text':'둥굴레차','claimed_from':'regular','task_id':'t3'},kit); assert c['data']['checkout_jwt'] and c['data']['cert']['cert_id']=='c1'
