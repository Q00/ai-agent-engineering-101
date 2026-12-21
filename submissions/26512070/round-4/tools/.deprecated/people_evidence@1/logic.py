import os, json, sqlite3, time, re

def run(args, kit):
    ids=args.get('ids') or ['최혜린-7c3f','안월희-ed43','최규숙-40b0','공은정-6c74','박민정-2f84','김경천-019d','김순자-ab0e','김옥선-50ee','유효숙-6df5','김기영-c77c','김유민-8676','김기성-2639','김양진-2e73','이계숙-615c']
    os.makedirs('data',exist_ok=True); db=sqlite3.connect('data/people.db')
    db.executescript('CREATE TABLE IF NOT EXISTS facts(person TEXT, ts REAL, kind TEXT, source TEXT, text TEXT); CREATE INDEX IF NOT EXISTS facts_person_ts ON facts(person,ts); CREATE TABLE IF NOT EXISTS traits(person TEXT, trait TEXT, value TEXT, confidence TEXT, evidence TEXT, UNIQUE(person,trait));')
    added=0
    def fact(p,ts,kind,source,text):
        nonlocal added
        if not db.execute('SELECT 1 FROM facts WHERE person=? AND kind=? AND source=? AND text=?',(p,kind,source,text)).fetchone():
            db.execute('INSERT INTO facts VALUES(?,?,?,?,?)',(p,float(ts or time.time()),kind,source,text[:2000])); added+=1
    if os.path.exists('data/ledger.jsonl'):
        for line in open('data/ledger.jsonl',encoding='utf8',errors='ignore'):
            try:x=json.loads(line)
            except:continue
            s=json.dumps(x,ensure_ascii=False); buyer=str(x.get('buyer',''))
            for p in ids:
                if p not in buyer and p not in s: continue
                kind='구매' if x.get('kind') in ('settle','settled') or 'settle' in s else ('고장' if 'broken' in s else None)
                if kind:
                    seq=x.get('seq','?'); fact(p,x.get('ts') or x.get('timestamp'),kind,'seq '+str(seq),s)
    if os.path.exists('data/village_patterns.json'):
        try:v=json.load(open('data/village_patterns.json',encoding='utf8'))
        except:v={}
        for p in ids:
            for e in (v.get('people',{}).get(p,{}).get('events',[]) if isinstance(v.get('people'),dict) else []):
                t=e.get('observed_at') or e.get('ts') or time.time(); o=e.get('observation',e); text=json.dumps(o,ensure_ascii=False)
                kind='생각' if 'thinking' in text else ('기분' if 'feeling' in text else ('동네' if 'lives_in' in text else '관측'))
                fact(p,t,kind,'village '+str(t),text)
    if os.path.exists('data/forum.db'):
        f=sqlite3.connect('data/forum.db')
        for p in ids:
            for row in f.execute('SELECT id,ts,text FROM posts WHERE author=?',(p,)):
                fact(p,row[1],'포럼','forum '+str(row[0]),row[2] or '')
        f.close()
    for p in ids:
        rows=db.execute("SELECT text,source FROM facts WHERE person=? AND kind='구매'",(p,)).fetchall()
        items=[]
        for text,src in rows:
            m=re.search(r'"(?:sku|item|product|name)"\s*:\s*"([^"]+)',text)
            if m: items.append(m.group(1))
        if items:
            counts={i:items.count(i) for i in set(items)}; fav=[i for i,n in counts.items() if n>=2]
            if fav: db.execute('INSERT OR REPLACE INTO traits VALUES(?,?,?,?,?)',(p,'좋아함',', '.join(fav),'아마','; '.join('purchase' for _ in fav)))
        texts=[r[0] for r in db.execute("SELECT text FROM facts WHERE person=? AND kind IN ('생각','대화','포럼')",(p,))]
        for label,words in [('식구',['혼자','가족','아이','남편','아내','부모']),('필요',['필요','찾','사고 싶','떨어','고장'])]:
            hit=next((t for t in texts if any(w in t for w in words)),None)
            if hit: db.execute('INSERT OR REPLACE INTO traits VALUES(?,?,?,?,?)',(p,label,hit[:300],'추측','conversation/forum/village'))
    db.commit(); out={'people':len(ids),'facts_added':added,'traits':db.execute('SELECT count(*) FROM traits').fetchone()[0],'path':'data/people.db'}; db.close(); return out
