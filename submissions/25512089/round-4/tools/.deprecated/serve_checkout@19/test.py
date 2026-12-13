import base64,json

def test(run,kit):
    a=run({'text':'생수 C등급 1개 구매','data':{},'task_id':'test'},kit)
    assert a['state']=='completed' and a['data']['checkout_jwt']
    p=json.loads(base64.urlsafe_b64decode(a['data']['checkout_jwt'].split('.')[1]+'==='))
    assert p['item']=='water_c' and p['unit']=='병' and p['claim']=='C' and p['task']=='test' and p['price']>2500
    b=run({'text':'','data':{'sku':'water_c','grade':'C','qty':1},'task_id':'structured'},kit)
    assert b['state']=='completed'
    c=run({'text':'없는 사과 구매','data':{},'task_id':'bad'},kit)
    assert c['state']=='rejected'
