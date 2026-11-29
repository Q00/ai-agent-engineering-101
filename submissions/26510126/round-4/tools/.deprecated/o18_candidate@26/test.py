def test(run,kit):
 import json
 with open('test_o18_candidate_locks.json','w') as f:json.dump({},f)
 for s in ['결제서 보내주세요','등급이 일치하는 거래 증명서 확인 후 결제서 부탁합니다','20구 미만 결제서 부탁합니다','10~15개 결제서 부탁합니다','결제서 발급하지 않아도 됩니다','결제서 알려주세요. 확인하고 살지 정할게요','찌개용 돼지고기 결제서 부탁합니다']:
  assert run({'text':s},kit)['checkout'] is None
