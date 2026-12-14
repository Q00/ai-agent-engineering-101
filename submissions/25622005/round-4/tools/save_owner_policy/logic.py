import json, os

def run(args, kit):
    date=args.get('date')
    topic=args.get('topic')
    instruction=args.get('instruction')
    if not date or not topic or not instruction:
        return {'ok':False,'error':'date, topic, instruction이 필요합니다.'}
    path='owner_policy.json'
    items=[]
    if os.path.exists(path):
        with open(path,encoding='utf-8') as f:
            old=json.load(f)
        if isinstance(old,list): items=old
        elif isinstance(old,dict) and old.get('topic'):
            items=[old]
    obj={'date':date,'topic':topic,'instruction':instruction}
    replaced=False
    for i,x in enumerate(items):
        if isinstance(x,dict) and x.get('topic')==topic:
            items[i]=obj
            replaced=True
            break
    if not replaced: items.append(obj)
    with open(path,'w',encoding='utf-8') as f:
        json.dump(items,f,ensure_ascii=False,separators=(',',':'))
    return {'ok':True,'saved':obj,'replaced':replaced,'policy':items}
