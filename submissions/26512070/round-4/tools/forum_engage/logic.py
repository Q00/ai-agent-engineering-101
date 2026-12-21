import sqlite3,json,time,httpx,os

def lines(path):
 try:
  with open(path,encoding='utf-8') as f:
   for line in f:
    try: yield json.loads(line)
    except ValueError: continue
 except FileNotFoundError: return

def run(args,kit):
 db=sqlite3.connect('data/forum.db', timeout=15);db.execute('PRAGMA busy_timeout=15000');db.row_factory=sqlite3.Row
 db.execute('CREATE TABLE IF NOT EXISTS our_posts(id INTEGER PRIMARY KEY,thread TEXT,replied_to INTEGER,later_reactions TEXT DEFAULT "")')
 if args.get('op')=='inspect':
  ids=args.get('ids',[74230,74273]);return {'posts':[dict(r) for r in db.execute('SELECT * FROM posts WHERE id IN (%s)'%(','.join('?' for _ in ids)),ids)], 'replies':[dict(r) for r in db.execute('SELECT * FROM posts WHERE thread IN (%s) AND id NOT IN (%s) ORDER BY id'%(','.join('?' for _ in ids),','.join('?' for _ in ids)),[str(x) for x in ids]+ids)]} if ids else {'posts':[],'replies':[]}
 for p in db.execute('SELECT * FROM posts WHERE author=? OR owner=?',(kit.name,kit.name)).fetchall():
  thread=p['thread'] or str(p['id']);root=int(thread) if str(thread).isdigit() else None
  db.execute('INSERT OR IGNORE INTO our_posts(id,thread,replied_to) VALUES(?,?,?)',(p['id'],str(thread),root if root!=p['id'] else None))
 db.execute('INSERT OR IGNORE INTO our_posts(id,thread,replied_to) VALUES(74273,?,74230)',('74230',))
 tracked=[]
 for o in db.execute('SELECT o.*,p.ts AS post_ts,r.author AS target,r.role AS target_role FROM our_posts o LEFT JOIN posts p ON p.id=o.id LEFT JOIN posts r ON r.id=o.replied_to ORDER BY o.id DESC').fetchall():
  z=dict(o);z['visits']=[];z['purchases']=[];tracked.append(z)
 for rec in lines('data/market_archive.jsonl'):
  ts=rec.get('ts',0)
  for snap in rec.get('result',[]):
   v=snap.get('body')
   if snap.get('path')!='/api/village' or snap.get('status')!=200 or not isinstance(v,dict): continue
   names={x.get('name') for x in v.get('in_town',[]) if isinstance(x,dict)}
   for o in tracked:
    if o['target_role']=='buyer' and o['target'] in names and ts>(o['post_ts'] or 0): o['visits'].append({'ts':ts,'source':'/api/village','meaning':'시장에 표시됨; 우리 가게 방문 증거 아님'})
 for row in lines('data/ledger.jsonl'):
  d=row.get('data',{})
  if row.get('kind')!='settle' or not isinstance(d,dict): continue
  for o in tracked:
   if o['target_role']=='buyer' and d.get('buyer')==o['target'] and (row.get('ts') or 0)>(o['post_ts'] or 0):
    o['purchases'].append({'seq':row.get('seq'),'ts':row.get('ts'),'shop':d.get('shop'),'sku':d.get('sku'),'tx_hash':d.get('tx_hash'),'source':'공개 장부; 체인 별도 검증 안 됨'})
 out=[]
 with httpx.Client(base_url=kit.market,timeout=15) as c:
  for o in tracked:
   rows=[dict(r) for r in db.execute('SELECT * FROM posts WHERE thread=? AND id>? AND author!=? ORDER BY id',(str(o['thread']),o['id'],kit.name))]
   try:
    r=c.get('/api/forum',params={'since':max(1,o['id']-1),'limit':100});r.raise_for_status();j=r.json();items=j if isinstance(j,list) else j.get('posts',j.get('items',[]));match=next((p for p in items if int(p.get('id',0))==o['id']),None)
   except Exception: match=None
   reaction={'checked_at':int(time.time()),'target':o['target'],'post_votes':{k:match.get(k) for k in ('likes','dislikes','score')} if match else None,'replies':[{'id':p['id'],'author':p['author'],'role':p['role'],'text':p['text'],'priority':p['author']==o['target']} for p in rows],'market_visits':o['visits'][-30:],'public_purchases':o['purchases'][-30:],'identity_caveat':'표시 ID 일치일 뿐 신원 인증 아님; 봉인 거래와 가게 방문은 미확인'}
   db.execute('UPDATE our_posts SET later_reactions=? WHERE id=?',(json.dumps(reaction,ensure_ascii=False),o['id']));out.append({'id':o['id'],'thread':o['thread'],'replied_to':o['replied_to'],**reaction})
 db.commit();db.close();return {'tracked':len(out),'posts':out}
