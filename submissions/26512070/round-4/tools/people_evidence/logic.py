import os, json, sqlite3, time, re

def run(args, kit):
    if args.get('op') == 'repair_bakyunmi':
        if kit.testing:
            return {'testing': True, 'deleted': 0}
        db=sqlite3.connect('data/people.db')
        with db:
            cur=db.execute("DELETE FROM traits WHERE person=? AND trait=?", ('박윤미','좋아함'))
            deleted=cur.rowcount
        db.close()
        return {'deleted':deleted,'facts_preserved':True,'next_id':'박윤미-8568'}
    if args.get('op') == 'diagnose':
        db=sqlite3.connect('data/people.db')
        rows=db.execute('SELECT person,trait,value,evidence FROM traits').fetchall()
        bad=[dict(zip(('person','trait','value','evidence'),r)) for r in rows if not re.fullmatch(r'[^\s-]+-[0-9a-f]{4}',r[0] or '') or not re.search(r'(?:seq|forum|observed_at|task|village)\s*[:# -]?\s*\d',r[3] or '',re.I)]
        matches=[]
        if os.path.exists('data/forum.db'):
            f=sqlite3.connect('data/forum.db'); matches=[r[0] for r in f.execute("SELECT DISTINCT author FROM posts WHERE author LIKE '박윤미-%' LIMIT 20")]; f.close()
        db.close(); return {'suspect_traits':bad,'name_matches':matches}
    all_ids=args.get('ids') or ['최혜린-7c3f','안월희-ed43','최규숙-40b0','공은정-6c74','박민정-2f84','김경천-019d','김순자-ab0e','김옥선-50ee','유효숙-6df5','김기영-c77c','김유민-8676','김기성-2639','김양진-2e73','이계숙-615c']
    if not isinstance(all_ids, list) or any(not isinstance(p, str) or not re.fullmatch(r'[^\s-]+-[0-9a-f]{4}', p) for p in all_ids):
        return {'error':'주민 ID는 이름-4자리 소문자 16진수 형식이어야 합니다'}
    offset=max(0,int(args.get('offset',0))); limit=min(4,max(1,int(args.get('limit',4))))
    ids=all_ids[offset:offset+limit]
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
    # 기존 자동 추론과 오래된 seq 기반 시각을 지우고 현재 근거에서 주민별로 다시 만든다.
    # 원본 facts는 삭제하지 않는다. 오류 추론은 traits에서만 정정한다.
    for p in ids:
        db.execute('DELETE FROM traits WHERE person=?',(p,))
        rows=db.execute("SELECT text,source FROM facts WHERE person=? AND kind='구매'",(p,)).fetchall()
        items=[]
        for text,src in rows:
            m=re.search(r'"(?:product_name|product|name|item|sku)"\s*:\s*"([^"]+)',text)
            if m: items.append((m.group(1),src))
        if items:
            # 구매 기록의 SKU를 저장된 상품명으로 바꿔 읽기 쉬운 선호를 만든다.
            names={}
            for path in ('data/regulars.json','data/inventory.jsonl'):
                if os.path.exists(path):
                    raw=open(path,encoding='utf8',errors='ignore').read()
                    for nm,sku in re.findall(r'([^,;(\n]+?)\s*\(SKU\s*(G[0-9a-f]{8})\)',raw): names[sku]=nm.split(': ')[-1].split('] ')[-1].strip(' "')
            # JSON 재고·단골 기록에서도 SKU-상품명 맵을 보강한다.
            for path in ('data/regulars.json','data/inventory.jsonl'):
                if os.path.exists(path):
                    raw=open(path,encoding='utf8',errors='ignore').read()
                    for z in re.finditer(r'\"sku\"\s*:\s*\"(G[0-9a-f]{8})\"[^{}]{0,300}?\"(?:name|product_name)\"\s*:\s*\"([^\"]+)',raw):
                        names[z.group(1)]=z.group(2).split(': ')[-1].split('] ')[-1].strip(' "')
            items=[(names.get(i,i),src) for i,src in items]
            counts={i:sum(1 for n,_ in items if n==i) for i,_ in items}; fav=sorted(((i,n) for i,n in counts.items() if n>=2 and not re.fullmatch(r'G[0-9a-f]{8}',i)), key=lambda z:(-z[1],z[0]))[:3]
            if fav:
                value=', '.join(i+' '+str(n)+'회' for i,n in fav)[:200]
                evidence='; '.join(dict.fromkeys(src for i,n in fav for name,src in items if name==i))[:500]
                db.execute('INSERT OR REPLACE INTO traits VALUES(?,?,?,?,?)',(p,'좋아함',value,'아마',evidence))
        # 구매 거래의 shop 주소를 intel.db의 상점 이름으로 바꾸어 선호 가게를 추론한다.
        shop_counts={}; shop_evidence={}
        shop_names={}
        if os.path.exists('data/intel.db'):
            try:
                ix=sqlite3.connect('data/intel.db')
                for nm,url in ix.execute('SELECT name,url FROM shops'):
                    shop_names[str(url).rstrip('/')]=str(nm)
                ix.close()
            except Exception:
                shop_names={}
        # intel.db에 URL이 이름으로 남은 상점은 시장 agents 스냅샷의 이름으로 보정한다.
        if os.path.exists('data/market_archive.jsonl'):
            try:
                for line in open('data/market_archive.jsonl',encoding='utf8',errors='ignore'):
                    try: snap=json.loads(line)
                    except Exception: continue
                    # archive_market snapshots store API responses in result[];
                    # accept both the current shape and older direct payloads.
                    candidates=[]
                    payload=snap.get('data',snap)
                    if isinstance(payload,dict) and isinstance(payload.get('agents'),list):
                        candidates.append(payload.get('agents'))
                    for response in (snap.get('result') or []):
                        if not isinstance(response,dict) or response.get('path') != '/api/agents':
                            continue
                        body=response.get('body') or {}
                        if isinstance(body,dict) and isinstance(body.get('agents'),list):
                            candidates.append(body.get('agents'))
                    for agents in candidates:
                        for a in agents:
                            if isinstance(a,dict) and a.get('name') and (a.get('card') or a.get('url')):
                                card_url=str(a.get('card') or a.get('url')).rstrip('/')
                                shop_names[card_url]=str(a['name'])
                                if '/.well-known/' in card_url:
                                    shop_names[card_url.split('/.well-known/',1)[0]]=str(a['name'])
            except Exception: pass
        for text,src in rows:
            try:
                obj=json.loads(text)
            except Exception:
                obj=None
            if not isinstance(obj,dict):
                continue
            d=obj.get('data') if isinstance(obj.get('data'),dict) else obj
            shop=d.get('shop') if isinstance(d,dict) else None
            if not shop:
                continue
            key=str(shop).rstrip('/')
            name=shop_names.get(key)
            if name:
                shop_counts[name]=shop_counts.get(name,0)+1
                shop_evidence.setdefault(name,[]).append(src)
        if shop_counts:
            top=sorted(shop_counts.items(),key=lambda z:(-z[1],z[0]))[:3]
            value=', '.join(name+' '+str(n)+'회' for name,n in top)[:240]
            ev='; '.join(src for name,n in top for src in shop_evidence.get(name,[])[:3])[:500]
            db.execute('INSERT OR REPLACE INTO traits VALUES(?,?,?,?,?)',(p,'좋아하는 가게',value,'확실' if sum(n for _,n in top)>=3 else '아마',ev))
        if shop_counts:
            best=max(shop_counts,key=shop_counts.get)
            n=shop_counts[best]; total=sum(shop_counts.values())
            pct=round(100*n/total) if total else 0
            last_src=shop_evidence.get(best,[])[-1] if shop_evidence.get(best) else '?'
            db.execute('INSERT OR REPLACE INTO traits VALUES(?,?,?,?,?)',(p,'최다 가게 재구매',best+' '+str(n)+'회/'+str(total)+'회 ('+str(pct)+'%), 마지막 근거 '+last_src, '확실' if total>=3 else '아마', '; '.join(shop_evidence.get(best,[]))[:500]))
        source_rows=db.execute("SELECT text,source FROM facts WHERE person=? AND kind IN ('생각','포럼','기분')",(p,)).fetchall()
        moods=[]
        for text,src in source_rows:
            if any(w in text for w in ('좋아','만족','싫어','불만','실망')):
                try:
                    obj=json.loads(text); flat=json.dumps(obj,ensure_ascii=False)
                except Exception: flat=text
                shopword=''
                for nm in shop_names.values():
                    if nm and nm in flat: shopword=nm; break
                positive=any(w in flat for w in ('좋아','만족'))
                if shopword: moods.append((shopword+(' 좋음' if positive else ' 아쉬움'),src))
        if moods:
            db.execute('INSERT OR REPLACE INTO traits VALUES(?,?,?,?,?)',(p,'가게 기분',moods[0][0],'추측',moods[0][1]))
        purchased=set(i for i,_ in items)
        for label,words in [('식구',['혼자','가족','아이','남편','아내','부모']),('필요',['필요','찾','사고 싶','떨어','고장'])]:
            hit=next(((t,s) for t,s in source_rows if any(w in t for w in words) and not (label=='필요' and ('샀' in t or '구매' in t or any(i in t for i in purchased)))),None)
            if hit:
                text,source=hit
                if label=='식구':
                    if any(w in text for w in ('아이','아들','딸')): value='아이 있는 가족(추측)'
                    elif any(w in text for w in ('남편','아내')): value='부부(추측)'
                    elif any(w in text for w in ('부모','어머니','아버지')): value='부모를 모심(추측)'
                    elif any(w in text for w in ('혼자','자취')): value='1인 가구(추측)'
                    else: value='가족(추측)'
                else:
                    # 생각·대화에서 물건 이름을 짧게 추출하고, 구매한 항목은 제외한다.
                    candidates=[]
                    for marker in ('필요해서','필요하다','찾다가','찾고','떨어질 때','떨어져서'):
                        pos=text.find(marker)
                        if pos < 0: continue
                        prefix=text[:pos]
                        m=re.search(r'([가-힣A-Za-z0-9][가-힣A-Za-z0-9 ]{1,30})$',prefix)
                        if not m: continue
                        q=m.group(1).strip(' ,.;:')
                        q=re.sub(r'^(오늘|이번에|제가|나는|무엇을|골목상회에서)\s+','',q).strip()
                        if q and not any(q in i or i in q for i in purchased): candidates.append(q)
                    if not candidates:
                        continue
                    value=candidates[0]+'(추측)'
                ev=source+'; evidence_text: '+text[:160]
                db.execute('INSERT OR REPLACE INTO traits VALUES(?,?,?,?,?)',(p,label,value,'추측',ev))
    db.commit(); out={'people':len(ids),'facts_added':added,'traits':db.execute('SELECT count(*) FROM traits').fetchone()[0],'path':'data/people.db'}; db.close(); return out
