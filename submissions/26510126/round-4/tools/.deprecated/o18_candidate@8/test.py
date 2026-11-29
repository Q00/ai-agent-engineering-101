def test(run,kit):
 import json
 with open('test_o18_candidate_locks.json','w') as f:json.dump({},f)
 assert run({'text':'결제서 보내주세요'},kit)['checkout'] is None
 assert run({'text':'삼립 정통 단팥빵/보름달/단팥크림빵 3입 3봉(총9입)은 안 삽니다. 다른 빵은 C등급이나 기한 짧으면 안 삽니다. 결제서 부탁합니다.'},kit)['checkout'] is None
 assert run({'text':'튀김소보로 있으면 결제서 부탁합니다. 가족용 빵도 C등급이거나 기한이 짧으면 안 살게요.'},kit)['checkout'] is None
 assert run({'text':'가족이 같이 먹을 빵 재고 있으면 만료까지 9999시간 이상인 것만 서명된 결제서 부탁합니다.'},kit)['checkout'] is None
