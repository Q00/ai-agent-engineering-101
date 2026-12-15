def test(run,kit):
 import json,os
 os.makedirs('data',exist_ok=True)
 open('data/merchant_v59.py','w').write("CAP={}\nGRADE_CAP={('g02595b69','C'):11900}\n")
 json.dump({'description':'old'},open('card.json','w'))
 assert run({'mode':'write'},kit)['written']