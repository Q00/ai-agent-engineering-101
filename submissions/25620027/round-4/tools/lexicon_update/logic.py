import json, os, time, tempfile, unicodedata, fcntl
from pathlib import Path

def norm(s):
    return ' '.join(unicodedata.normalize('NFKC', s).casefold().split())

def need(ok):
    if not ok: raise ValueError('invalid_candidate_or_state')

def update(args, root, now):
    need(set(args)=={'op','candidates'} and args['op']=='update')
    rows=args['candidates']; need(isinstance(rows,list) and 1<=len(rows)<=10)
    with (root/'lexicon.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        cat=json.loads((root/'catalog_index.json').read_text()); items=cat['items']
        skus=set(items) if isinstance(items,dict) else {x['sku'] for x in items}
        path=root/'lexicon.json'
        state=json.loads(path.read_text()) if path.exists() else {'aliases':{},'history':[]}
        aliases=state['aliases']; seen=set(); changes=[]
        for r in rows:
            need(isinstance(r,dict) and not set(r)-{'expression','sku','reason','active','evidence'})
            k=norm(r['expression']); sku=r['sku']; active=r.get('active',True); reason=r['reason']
            need(2<=len(k)<=20 and k not in seen and sku in skus and type(active) is bool and isinstance(reason,str) and bool(reason.strip()))
            seen.add(k)
            for source in (cat['aliases'],aliases):
                for key,value in source.items():
                    if norm(key)==k: need((value['sku'] if isinstance(value,dict) else value)==sku)
            previous=aliases.get(k)
            if not active:
                need(previous is not None and previous['active'] is True)
                e=r['evidence']; need(set(e)=={'visits','category_visits','category_sales'})
                n=e['category_visits']; s=e['category_sales']; visits=e['visits']; tasks=set(); sales=0
                need(type(n) is int and type(s) is int and 0<=s<=n and n>0 and isinstance(visits,list))
                for v in visits:
                    need(set(v)=={'task_id','at','sold'} and isinstance(v['task_id'],str) and bool(v['task_id'].strip()) and v['task_id'] not in tasks and type(v['at']) in (int,float) and now-21600<=v['at']<=now and type(v['sold']) is bool)
                    tasks.add(v['task_id']); sales+=v['sold']
                need(len(tasks)>=5 and 2*sales*n<s*len(tasks))
            else: need('evidence' not in r)
            after={'sku':sku,'active':active}
            changes.append({'at':now,'expression':k,'before':previous,'after':after,'reason':reason,**({'evidence':r['evidence']} if not active else {})})
        for c in changes: aliases[c['expression']]=c['after']
        state['history'].extend(changes)
        fd,tmp=tempfile.mkstemp(dir=root,prefix='.lexicon-')
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:
                json.dump(state,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
        return {'updated':len(changes)}

def run(args,kit):
    try: return update(args,Path('state'),time.time())
    except (ValueError,TypeError,KeyError,AttributeError,OSError): return {'error':'invalid_update_or_unavailable_state'}
