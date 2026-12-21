import sqlite3,json,time,httpx

def run(args,kit):
 db=sqlite3.connect('data/forum.db');db.row_factory=sqlite3.Row
 db.execute('CREATE TABLE IF NOT EXISTS our_posts(id INTEGER PRIMARY KEY,thread TEXT,replied_to INTEGER,later_reactions TEXT DEFAULT "")')
 if args.get('op')=='inspect':
  ids=args.get('ids',[74230,74273]);return {'posts':[dict(r) for r in db.execute('SELECT * FROM posts WHERE id IN (%s)'%(','.join('?' for _ in ids)),ids)]}
 own=db.execute("SELECT * FROM posts WHERE author=? OR owner=?",(kit.name,kit.name)).fetchall()
 for p in own:
  thread=p['thread'] or str(p['id']);root=int(thread) if str(thread).isdigit() else None
  db.execute('INSERT OR IGNORE INTO our_posts(id,thread,replied_to) VALUES(?,?,?)',(p['id'],str(thread),root if root!=p['id'] else None))
 db.execute('INSERT OR IGNORE INTO our_posts(id,thread,replied_to) VALUES(74273,?,74230)',('74230',))
 out=[]
 with httpx.Client(base_url=kit.market,timeout=15) as c:
  for o in db.execute('SELECT * FROM our_posts ORDER BY id DESC').fetchall():
   rows=[dict(r) for r in db.execute('SELECT * FROM posts WHERE thread=? AND id>? ORDER BY id',(str(o['thread']),o['id']))]
   # Fetch an overlapping page to refresh mutable vote counts, when possible.
   try:
    r=c.get('/api/forum',params={'since':max(1,o['id']-1),'limit':100});j=r.json();items=j if isinstance(j,list) else j.get('posts',j.get('items',[]))
    match=next((p for p in items if int(p.get('id',0))==o['id']),None)
   except Exception:match=None
   reaction={'checked_at':int(time.time()),'post_votes':{k:match.get(k) for k in ('likes','dislikes','score')} if match else None,'replies':[{'id':p['id'],'author':p['author'],'role':p['role'],'text':p['text']} for p in rows],'visits_or_purchases':'미확인'}
   db.execute('UPDATE our_posts SET later_reactions=? WHERE id=?',(json.dumps(reaction,ensure_ascii=False),o['id']))
   out.append({'id':o['id'],'thread':o['thread'],'replied_to':o['replied_to'],**reaction})
 db.commit();db.close();return {'tracked':len(out),'posts':out}
