def test(run,kit):
 for text in ['C등급은 안 삽니다. 빵 결제서 주세요','계란 구매합니다','B등급 20구 7560원 구매합니다']:
  r=run({'text':text},kit)
  assert 'data' not in r and r.get('state')=='completed'
