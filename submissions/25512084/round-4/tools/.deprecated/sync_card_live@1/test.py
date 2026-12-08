import json,os
def test(run,kit):
    os.makedirs('data',exist_ok=True)
    open('data/merchant_v59.py','w').write("CAP={'g35745411':5900}\nGRADE_CAP={('gab7c8b3d','C'):5300}\n")
    json.dump({'name':'x','skills':[]},open('card.json','w'))
    x=run({},kit)
    assert isinstance(x,dict) and 'ok' in x
    assert 'description' in x or 'error' in x
