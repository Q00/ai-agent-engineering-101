def test(run,kit):
 import json
 with open('test_o18_candidate_locks.json','w') as f:json.dump({},f)
 for s in ['결제서 보내주세요','인증서 등급 일치 확인 필수 결제서 부탁합니다','20구 미만 결제서 부탁합니다','결제서 발급하지 않아도 됩니다']:
  assert run({'text':s},kit)['checkout'] is None
