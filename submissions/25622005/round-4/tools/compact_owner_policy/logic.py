import json

def run(args, kit):
    items=args.get('items',[])
    if not isinstance(items,list): return {'ok':False,'error':'items must be a list'}
    raw=json.dumps(items,ensure_ascii=False,separators=(',',':'))
    if len(raw)>1500: return {'ok':False,'length':len(raw),'error':'too long'}
    with open('owner_policy.json','w',encoding='utf-8') as f: f.write(raw)
    with open('owner_policy.json',encoding='utf-8') as f: check=json.load(f)
    return {'ok':isinstance(check,list),'length':len(json.dumps(check,ensure_ascii=False,separators=(',',':'))),'content':check}
