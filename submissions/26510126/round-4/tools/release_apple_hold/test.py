import json

def test(run,kit):
 p='test_cutover.json'
 with open(p,'w',encoding='utf-8') as f: json.dump({'held':['u-7d105d475b23','other']},f)
 r=run({},kit)
 assert r['ok'] and r['was_held']
 with open(p,encoding='utf-8') as f: d=json.load(f)
 assert d['held']==['other']
