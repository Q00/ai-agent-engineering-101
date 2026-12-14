import json,time,httpx,datetime

def choose(units,held,lines,now):
    candidates=[]
    for u in units:
        if u.get('sku')!='G159be1f8' or str(u.get('grade','')).upper() not in ('A','B') or str(u.get('unit')) in held: continue
        try:
            e=u.get('expires_at'); e=float(e) if isinstance(e,(int,float)) else datetime.datetime.fromisoformat(str(e).replace('Z','+00:00')).timestamp()
        except Exception: continue
        if e<=now: continue
        match=next(((l,v) for l in lines for v in l.get('units',[]) if str(v.get('unit'))==str(u.get('unit')) and l.get('sku')==u.get('sku') and str(l.get('grade','')).upper()==str(u.get('grade','')).upper()),None)
        if match and match[1].get('price') is not None: candidates.append((e,u,match[0],match[1]))
    if len(candidates)<2:return None
    return min(candidates,key=lambda x:x[0])

def run(args,kit):
    ns={};exec(compile(open('tools/forumpost/logic.py',encoding='utf-8').read(),'forumpost','exec'),ns)
    original=ns['run']; a=dict(args)
    if a.get('thread'):return original(a,kit)
    try:
        now=time.time(); d=json.load(open('data/product_dict.json',encoding='utf-8'))
        if '취나물' not in json.dumps(d,ensure_ascii=False):return original(a,kit)
        r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10);r.raise_for_status();units=r.json()['units']
        rows=[json.loads(l) for l in open('data/book.jsonl',encoding='utf-8') if l.strip()]
        held={str(x.get('unit')) for x in rows if x.get('type')=='reservation' and float(x.get('reserved_until') or 0)>now}
        s={};exec(compile(open('tools/shelf/logic.py',encoding='utf-8').read(),'shelf','exec'),s)
        lines=s['shelf'](units,held,now); chosen=choose(units,held,lines,now)
        if chosen:
            e,u,l,v=chosen; name=str(l.get('name') or u.get('name') or '')
            if '취나물' in name:
                hours=max(0,int((e-now)/3600));price=int(v['price']);grade=str(u['grade']).upper()
                a['text']=f'[아마-ZONE] {name} · {grade}등급 · 남은 {hours}시간 · {price:,}크레딧\n'+str(a.get('text',''))
    except Exception:pass
    return original(a,kit)
