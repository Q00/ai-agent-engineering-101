def test(run,kit):
 r=run({'text':'단팥빵 가격과 기한 알려주세요. 아직 결제서는 부탁드리지 않을게요.'},kit)
 assert '발급하거나' in r['reply'] and 'data' not in r and r['state']=='input_required'
 r=run({'text':'취나물 포장량이 몇 g인가요? 소포장인가요?'},kit)
 assert '확인할 수 없습니다' in r['reply'] and 'data' not in r
