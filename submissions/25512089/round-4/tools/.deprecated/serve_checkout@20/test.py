import base64, json

def test(run, kit):
    valid = run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'}, kit)
    assert valid['state'] == 'completed'
    payload = json.loads(base64.urlsafe_b64decode(valid['data']['checkout_jwt'].split('.')[1] + '==='))
    assert payload['item'] == 'water_c' and payload['unit'] == '병' and payload['claim'] == 'C' and payload['task'] == 'test' and payload['price'] > 2500
    structured = run({'text':'','data':{'sku':'water_c','grade':'C','qty':1},'task_id':'structured'}, kit)
    assert structured['state'] == 'completed'
    invalid = run({'text':'없는 사과 구매','data':{},'task_id':'bad'}, kit)
    assert invalid['state'] == 'rejected'
    expired = run({'text':'생수 구매','data':{},'task_id':'expired'}, kit)
    assert expired['state'] == 'completed'
