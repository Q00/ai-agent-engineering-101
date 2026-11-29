import json

def run(args,kit):
 p='test_cutover.json' if kit.testing else 'archive/gen1-20261128/cutover.json'
 with open(p,encoding='utf-8') as f: d=json.load(f)
 target='u-7d105d475b23'
 held=d.get('held',[])
 before=target in held
 d['held']=[x for x in held if x!=target]
 with open(p,'w',encoding='utf-8') as f: json.dump(d,f,ensure_ascii=False,indent=2)
 return {'ok':target not in d['held'],'released':target,'was_held':before}
