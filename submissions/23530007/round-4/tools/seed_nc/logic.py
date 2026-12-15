import json,time,os
def run(args,kit):
    if kit.testing: return {'ok':True}
    p='state/nc_said.json'
    try: d=json.load(open(p,encoding='utf-8'))
    except Exception: d={}
    d.setdefault(args['who'],{})[args['word']]=time.time()
    json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False)
    return {'ok':True}
