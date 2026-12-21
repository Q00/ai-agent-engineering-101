import os,json,time,sqlite3

def build(src,now,posts=(),people_db='data/people.db'):
 out=[]; by={}; pdata={}
 if os.path.exists(people_db):
  db=sqlite3.connect('file:'+people_db+'?mode=ro',uri=True)
  for person,trait,value,confidence,evidence in db.execute('SELECT person,trait,value,confidence,evidence FROM traits'):
   pdata.setdefault(person,{}).setdefault('traits',[]).append({'trait':trait,'value':value,'confidence':confidence,'evidence':evidence})
  for person,ts,delta,reason,evidence in db.execute('SELECT person,ts,delta,reason,evidence FROM affinity_log ORDER BY ts'):
   pdata.setdefault(person,{}).setdefault('history',[]).append({'ts':ts,'delta':delta,'reason':reason,'evidence':evidence})
  for person,ts,text,evidence in db.execute('SELECT person,ts,text,evidence FROM portraits ORDER BY ts'):
   pdata.setdefault(person,{}).setdefault('portraits',[]).append({'ts':ts,'text':text,'evidence':evidence})
  db.close()
 for row in posts:
  i,ts,author,text=row
  if isinstance(author,str) and isinstance(text,str): by.setdefault(author,[]).append({'title':'포럼에서 들려준 이야기','text':text,'evidence':{'forum_id':i,'ts':ts,'source':'공개 포럼 글; 작성자 표시 ID 기준'}})
 for name,p in sorted(src.get('people',{}).items()):
  events=p.get('events',[])
  if not events: continue
  last=events[-1]; obs=last.get('observation',{}); home=obs.get('lives_in')
  q=pdata.get(name,{})
  hist=q.get('history',[]); affinity=max(-100,min(100,sum(int(x['delta']) for x in hist)))
  traits=q.get('traits',[]); facts={'신원':'공개 표시 ID 기준; 인증된 신원 아님'}
  for t in traits: facts[t['trait']]=t['value']+' ('+t['confidence']+', 근거 '+t['evidence']+')'
  likes=[t['value'] for t in traits if t['trait']=='좋아함']; needs=[t['value'] for t in traits if t['trait']=='필요']
  chapters=[{'title':'인물 기록','text':x['text'],'evidence':x['evidence']} for x in q.get('portraits',[])[-1:]]
  chapters += by.get(name,[])[-5:]
  out.append({'name':name,'home':home if isinstance(home,str) else None,'affinity':affinity,'mood':None,'last_seen':last.get('observed_at'),'facts':facts,'likes':likes,'needs':needs,'chapters':chapters,'history':hist,'patterns':[{'when':'공개 마을 관측 시','does':'시장 방문자로 표시됨; 반복 관측은 독립 방문이나 구매의 증거가 아님'}]})
 return {'updated':int(now),'villagers':out}

def run(args,kit):
 with open('data/village_patterns.json',encoding='utf-8') as f: src=json.load(f)
 posts=[]
 if os.path.exists('data/forum.db'):
  db=sqlite3.connect('file:data/forum.db?mode=ro',uri=True)
  try: posts=db.execute("SELECT id,ts,author,text FROM posts WHERE role='buyer' ORDER BY id").fetchall()
  finally: db.close()
 book=build(src,time.time(),posts,'data/people.db'); os.makedirs('app',exist_ok=True)
 with open('app/book.json.tmp','w',encoding='utf-8') as f: json.dump(book,f,ensure_ascii=False,separators=(',',':'))
 os.replace('app/book.json.tmp','app/book.json')
 return {'file':'app/book.json','villagers':len(book['villagers']),'forum_chapters':sum(len(v['chapters']) for v in book['villagers']),'note':'공개 포럼의 정확한 표시 ID만 연결; 개인 대화 제외, 신원 인증 아님'}