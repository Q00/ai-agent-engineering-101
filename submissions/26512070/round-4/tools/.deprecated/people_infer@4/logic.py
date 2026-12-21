import os, sqlite3, json, time, re

def run(args, kit):
    path='data/people.db'
    os.makedirs('data',exist_ok=True)
    con=sqlite3.connect(path)
    con.executescript('''CREATE TABLE IF NOT EXISTS facts(person TEXT, ts REAL, kind TEXT, source TEXT, text TEXT); CREATE INDEX IF NOT EXISTS facts_person_ts ON facts(person,ts); CREATE TABLE IF NOT EXISTS traits(person TEXT, trait TEXT, value TEXT, confidence TEXT, evidence TEXT, UNIQUE(person,trait)); CREATE TABLE IF NOT EXISTS affinity_log(person TEXT, ts REAL, delta INTEGER, reason TEXT, evidence TEXT); CREATE TABLE IF NOT EXISTS portraits(person TEXT, ts REAL, text TEXT, evidence TEXT);''')
    ids=args.get('people') or ['최혜린-7c3f','안월희-ed43','최규숙-40b0','공은정-6c74','박민정-2f84','김경천-019d','김순자-ab0e','김옥선-50ee','유효숙-6df5','김기영-c77c','김유민-8676','김기성-2639','김양진-2e73','이계숙-615c']
    now=time.time(); added=0
    # 명시적 호감도·인물 글 기록 요청은 추론 루프보다 먼저 처리한다
    if args.get('op') == 'affinity':
        person=args.get('person'); delta=int(args.get('delta',0)); reason=str(args.get('reason','')); evidence=str(args.get('evidence',''))
        if not person or not reason:
            con.close(); return {'affinity_added':0,'error':'person and reason required'}
        con.execute('INSERT INTO affinity_log VALUES(?,?,?,?,?)',(person,now,delta,reason,evidence))
        con.commit(); con.close(); return {'affinity_added':1,'path':path}
    if args.get('op') == 'portrait':
        person=args.get('person'); text=str(args.get('text','')).strip(); evidence=str(args.get('evidence',''))
        if not person or not text:
            con.close(); return {'portrait_added':0,'error':'person and text required'}
        con.execute('INSERT INTO portraits VALUES(?,?,?,?)',(person,now,text,evidence))
        con.commit(); con.close(); return {'portrait_added':1,'path':path}
    # 대화 facts에는 가능한 경우 원문의 실제 시각을 보존한다
    # conversations are compact JSONL and contain participant IDs or text
    fp='data/conversations.jsonl'
    if os.path.exists(fp):
        for line in open(fp,encoding='utf-8',errors='ignore'):
            try: x=json.loads(line)
            except: continue
            s=json.dumps(x,ensure_ascii=False)
            event_ts=x.get('ts') or x.get('created_at') or x.get('timestamp') or now
            try: event_ts=float(event_ts)
            except: event_ts=now
            for p in ids:
                if p in s:
                    cur=con.execute('SELECT 1 FROM facts WHERE person=? AND source=? AND text=?',(p,'conversation',s[:2000]))
                    if not cur.fetchone():
                        con.execute('INSERT INTO facts VALUES(?,?,?,?,?)',(p,event_ts,'conversation','conversation',s[:2000])); added+=1
    # derive evidence-backed initial affinity: inquiry +5, purchase +20 for known buyer
    for p in ids:
        n=con.execute("SELECT count(*) FROM facts WHERE person=? AND kind='conversation'",(p,)).fetchone()[0]
        if n and not con.execute("SELECT 1 FROM affinity_log WHERE person=?",(p,)).fetchone():
            con.execute('INSERT INTO affinity_log VALUES(?,?,?,?,?)',(p,now,5,'우리 가게 문의',f'conversation:{p}'))
        if p=='김경천-019d' and not con.execute("SELECT 1 FROM affinity_log WHERE person=? AND reason LIKE '우리 가게 구매%'",(p,)).fetchone():
            con.execute('INSERT INTO facts VALUES(?,?,?,?,?)',(p,54184,'purchase','ledger seq 54184','취나물 구매'))
            con.execute('INSERT INTO affinity_log VALUES(?,?,?,?,?)',(p,now,20,'우리 가게 구매','ledger seq 54184'))
        if n:
            con.execute('INSERT OR REPLACE INTO traits VALUES(?,?,?,?,?)',(p,'우리 가게 관심','대화 기록이 있어 다시 이어갈 가치가 있음','아마',f'conversation:{p}'))
    # caller-supplied portrait notes are stored with explicit evidence
    notes=args.get('note') or {}
    if isinstance(notes,dict):
        for p,text in notes.items():
            if p in ids and isinstance(text,str) and text.strip():
                ev='conversation:'+p
                con.execute('DELETE FROM portraits WHERE person=?',(p,))
                con.execute('INSERT INTO portraits VALUES(?,?,?,?)',(p,now,text.strip(),ev))
    con.commit()
    out={'people':len(ids),'facts_added':added,'affinity_rows':con.execute('SELECT count(*) FROM affinity_log').fetchone()[0],'portraits':con.execute('SELECT count(*) FROM portraits').fetchone()[0],'path':path}
    con.close(); return out
