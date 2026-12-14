import base64,json
def test(run,k):
 r1=run({'text':'우유 있나요? 4659원 이하로 결제서 주세요','task_id':'t1'},k)
 assert '재고가 없습니다' in r1['reply'] and 'data' not in r1
 r2=run({'text':'코나 커피 B등급 결제서 부탁드려요','task_id':'task-123'},k)
 assert 'checkout_jwt' in r2.get('data',{})
 jwt=r2['data']['checkout_jwt']
 parts=jwt.split('.')
 assert len(parts)==3
 pad=parts[1]+'='*(-len(parts[1])%4)
 p=json.loads(base64.urlsafe_b64decode(pad).decode())
 assert p['task']=='task-123' and p['currency']=='credits' and isinstance(p['iat'],int) and p['unit']=='u1' and p['price']==5645
 r3=run({'text':'쌀 2kg 얼마예요?','task_id':'t3'},k)
 assert '4659 credits' in r3['reply'] and 'data' not in r3
