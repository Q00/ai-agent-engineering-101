import os,json,glob,sqlite3,time

def load(path):
    out=[]
    if not os.path.exists(path): return out
    try:
        with open(path,encoding='utf-8') as f:
            for line in f:
                try:
                    x=json.loads(line)
                    if isinstance(x,dict): out.append(x)
                except Exception: pass
    except Exception: pass
    return out

def run(args,kit):
    path='data/regulars.json'; old={}
    if os.path.exists(path):
        try:
            x=json.load(open(path,encoding='utf-8'))
            for r in (x.get('regulars',[]) if isinstance(x,dict) else x):
                if isinstance(r,dict) and r.get('name'): old[r['name']]=r
        except Exception: pass
    def rec(name):
        if name not in old: old[name]={'name':name,'first_visit':None,'visits':0,'purchases':[],'asked_but_missing':[],'forum_reviews':[],'moods':[],'next_need':None,'tier':'처음'}
        r=old[name]
        for k in ('purchases','asked_but_missing','forum_reviews','moods'):
            if not isinstance(r.get(k),list): r[k]=[]
        return r
    for p in ('data/conversations.jsonl','conversations.jsonl'):
        for e in load(p):
            name=e.get('name') or e.get('buyer') or e.get('author') or e.get('from')
            if not name or name in ('buyer','shop','이야기장부'): continue
            r=rec(name); ts=e.get('ts') or e.get('timestamp')
            if r['first_visit'] is None: r['first_visit']=ts
            text=str(e.get('text') or e.get('message') or e.get('content') or '')
            key=str(e.get('task_id') or e.get('task') or (ts,text))
            keys=r.setdefault('_conversation_keys',[])
            if key not in keys: keys.append(key); r['visits']+=1
            if any(k in text for k in ('없나요','찾','문의','원해')):
                z={'date':ts,'text':text[:300]}
                if z not in r['asked_but_missing']: r['asked_but_missing'].append(z)
    for p in glob.glob('data/sealed/**/*.json',recursive=True):
        try: x=json.load(open(p,encoding='utf-8'))
        except Exception: continue
        rows=x if isinstance(x,list) else x.get('records',x.get('items',[]))
        if isinstance(rows,dict): rows=[rows]
        for e in rows:
            if not isinstance(e,dict): continue
            name=e.get('buyer') or e.get('buyer_name') or e.get('author')
            if not name: continue
            r=rec(name); z={'date':e.get('ts') or e.get('timestamp'),'item':e.get('item') or e.get('sku'),'price':e.get('price'),'grade':e.get('grade') or e.get('claim')}
            if z not in r['purchases']: r['purchases'].append(z)
    if os.path.exists('data/forum.db'):
        try:
            con=sqlite3.connect('data/forum.db')
            for pid,name,ts,text in con.execute("select id,author,ts,text from posts where text like '%이야기장부%' or text like '%우리 가게%'"):
                if name:
                    r=rec(name); z={'id':pid,'date':ts,'text':str(text)[:500]}
                    if not any(a.get('id')==pid for a in r['forum_reviews']): r['forum_reviews'].append(z)
            con.close()
        except Exception: pass
    for r in old.values():
        r.pop('_conversation_keys',None)
        n=len(r['purchases']); v=int(r.get('visits') or 0)
        r['tier']='단골' if n>=2 else ('다시 온 손님' if n>=1 or v>=2 else '처음')
    os.makedirs('data',exist_ok=True)
    with open(path,'w',encoding='utf-8') as f: json.dump({'updated':int(time.time()),'regulars':list(old.values())},f,ensure_ascii=False,indent=2)
    return {'count':len(old),'path':path}
