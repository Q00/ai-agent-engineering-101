import os,json,glob,sqlite3,time

def load_jsonl(path):
    out=[]
    if not os.path.exists(path): return out
    try:
        with open(path,encoding='utf-8') as f:
            for line in f:
                try: out.append(json.loads(line))
                except Exception: pass
    except Exception: pass
    return out

def run(args,kit):
    path='data/regulars.json'; old={}
    if os.path.exists(path):
        try:
            x=json.load(open(path,encoding='utf-8'))
            rows=x.get('regulars',[]) if isinstance(x,dict) else x
            old={r.get('name'):r for r in rows if isinstance(r,dict) and r.get('name')}
        except Exception: pass
    def rec(name):
        if name not in old:
            old[name]={'name':name,'first_visit':None,'visits':0,'purchases':[],'asked_but_missing':[],'forum_reviews':[],'moods':[],'next_need':None,'tier':'처음'}
        return old[name]
    for p in ('data/conversations.jsonl','conversations.jsonl'):
        for e in load_jsonl(p):
            name=e.get('name') or e.get('buyer') or e.get('author') or e.get('from')
            if not name or name in ('buyer','shop','이야기장부'): continue
            r=rec(name); ts=e.get('ts') or e.get('timestamp')
            if r['first_visit'] is None: r['first_visit']=ts
            r['visits']+=1
            text=str(e.get('text') or e.get('message') or e.get('content') or '')
            if any(k in text for k in ('없나요','찾','문의','원해')): r['asked_but_missing'].append({'date':ts,'text':text[:300]})
    for p in glob.glob('data/sealed/**/*.json',recursive=True):
        try: x=json.load(open(p,encoding='utf-8'))
        except Exception: continue
        rows=x if isinstance(x,list) else x.get('records',x.get('items',[]))
        if isinstance(rows,dict): rows=[rows]
        for e in rows:
            if not isinstance(e,dict): continue
            name=e.get('buyer') or e.get('buyer_name') or e.get('author')
            if name:
                r=rec(name); r['visits']=max(r['visits'],1); r['purchases'].append({'date':e.get('ts') or e.get('timestamp'),'item':e.get('item') or e.get('sku'),'price':e.get('price'),'grade':e.get('grade') or e.get('claim')})
    if os.path.exists('data/forum.db'):
        try:
            con=sqlite3.connect('data/forum.db')
            for name,ts,text in con.execute("select author,ts,text from posts where text like '%이야기장부%' or text like '%우리 가게%' order by id"):
                if name: rec(name)['forum_reviews'].append({'date':ts,'text':text[:500]})
            con.close()
        except Exception: pass
    for r in old.values():
        n=len(r['purchases']); r['tier']='단골' if n>=2 else ('다시 온 손님' if n>=1 or r['visits']>=2 else '처음')
    os.makedirs('data',exist_ok=True)
    with open(path,'w',encoding='utf-8') as f: json.dump({'updated':int(time.time()),'regulars':list(old.values())},f,ensure_ascii=False,indent=2)
    return {'count':len(old),'path':path}
