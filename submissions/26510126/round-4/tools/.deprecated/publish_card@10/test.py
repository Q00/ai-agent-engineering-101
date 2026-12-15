def test(run,kit):
 r=run({},kit)
 assert '선택한 등급' in r['card']['description']
 assert '실제 결제 완료는 확인하지 못했습니다' not in r['card']['description']
 assert r['card']['skills'][0]['id']=='shop'
