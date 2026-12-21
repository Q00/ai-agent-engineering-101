import os,json,time

def run(args,kit):
    root='data/reservations'; now=time.time(); released=[]
    if not os.path.isdir(root): return {'released':[]}
    for fn in os.listdir(root):
        if not fn.endswith('.json'): continue
        p=os.path.join(root,fn)
        try:
            with open(p,encoding='utf-8') as f: d=json.load(f)
        except Exception: continue
        if d.get('state')=='reserved' and now-os.path.getmtime(p)>7200:
            released.append(d.get('unit') or d.get('unit_id') or fn)
            os.remove(p)
    return {'released':released,'count':len(released)}
