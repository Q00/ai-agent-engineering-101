def test(run,kit):
 import json
 with open('test_o18_candidate_locks.json','w') as f:json.dump({},f)
 assert run({'text':'결제서 보내주세요'},kit)['checkout'] is None
 assert run({'text':'안녕하세요'},kit)['checkout'] is None
