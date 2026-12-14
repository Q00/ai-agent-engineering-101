import json

def test(run, kit):
    result=run({'paths':['/api/chain','/api/demand']},kit)
    result.encode('ascii')
    data=json.loads(result)
    assert data['/api/chain']['status']==200
    assert '/api/demand' in data
