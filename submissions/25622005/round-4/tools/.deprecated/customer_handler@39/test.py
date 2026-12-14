def test(run, kit):
 r1=run({'text':'고구마스틱 500g 얼마예요?'},kit)
 assert '3246' in r1['reply'] and 'B등급' in r1['reply']
 r2=run({'text':'코나 커피 B등급 이상 5645원 결제서 보내주세요','task_id':'t1'},kit)
 assert 'checkout_jwt' in r2.get('data',{}) and r2['data']['unit']=='u1'
 r3=run({'text':'없는물건123 있나요?'},kit)
 assert '없습니다' in r3['reply']
