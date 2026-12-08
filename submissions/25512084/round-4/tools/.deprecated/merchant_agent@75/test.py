def test(run,kit):
 r=run({'text':'두 사람이 먹을 소량 포장 계란 재고와 가격만 알려주세요'},kit)
 assert r['state']=='input_required' and 'data' not in r and '40구' in r['reply']
