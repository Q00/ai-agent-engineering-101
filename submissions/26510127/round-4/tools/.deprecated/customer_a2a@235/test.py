import base64,json

def test(run,kit):
 r=run({'text':'소파 구매할게요','task_id':'t1'},kit); assert 'checkout_jwt' in r['data']; parts=r['data']['checkout_jwt'].split('.'); assert len(parts)==3
 p=json.loads(base64.urlsafe_b64decode(parts[1]+'='*((4-len(parts[1])%4)%4)))
 for k in ['id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private']: assert k in p
 assert p['shop_url'] and p['item'] and p['unit']
 r=run({'text':'없는상품'},kit); assert '현재 보유 카테고리:' in r['reply']