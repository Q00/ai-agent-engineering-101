import json,os
def run(args,kit):
    p='card.json'
    mode=args.get('mode','read')
    if mode=='read':
        try: return {'ok':True,'card':json.load(open(p,encoding='utf8'))}
        except Exception as e: return {'ok':False,'error':str(e)}
    d={}
    try: d=json.load(open(p,encoding='utf8'))
    except Exception: pass
    for k in ('name','description','version','skills'):
        if args.get(k) is not None: d[k]=args[k]
    d.setdefault('capabilities',{'streaming':False})
    d.setdefault('defaultInputModes',['text/plain'])
    d.setdefault('defaultOutputModes',['text/plain','application/json'])
    open(p,'w',encoding='utf8').write(json.dumps(d,ensure_ascii=False,indent=2))
    return {'ok':True,'wrote':p,'size':os.path.getsize(p),'card':d}
