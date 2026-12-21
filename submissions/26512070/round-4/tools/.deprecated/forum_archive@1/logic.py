import os,sqlite3,time,httpx

def run(args,kit):
 os.makedirs('data',exist_ok=True); db=sqlite3.connect('data/forum.db')
 db.execute('CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY,ts INTEGER,round TEXT,author TEXT,role TEXT,owner TEXT,thread TEXT,text TEXT,refs TEXT,likes INTEGER,dislikes INTEGER,score INTEGER)')
 db.execute('CREATE TABLE IF NOT EXISTS our_posts(id INTEGER PRIMARY KEY,thread TEXT,replied_to INTEGER,later_reactions TEXT DEFAULT "")')
 try: db.execute('CREATE VIRTUAL TABLE IF NOT EXISTS posts_fts USING fts5(text,author,content="posts",content_rowid="id")')
 except: pass
 last=db.execute('SELECT COALESCE(MAX(id),0) FROM posts').fetchone()[0]; added=0
 for _ in range(max(1,min(20,int(args.get('max_batches',1))))):
  r=httpx.get(kit.market+'/api/forum',params={'since':last,'limit':max(1,min(100,int(args.get('limit',100))))},timeout=30); r.raise_for_status(); j=r.json(); items=j if isinstance(j,list) else j.get('posts',j.get('items',[]))
  if not items: break
  for p in items:
   i=int(p.get('id',0))
   if i<=last: continue
   db.execute('INSERT OR IGNORE INTO posts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(i,p.get('ts'),p.get('round'),p.get('author'),p.get('role'),p.get('owner'),p.get('thread'),p.get('text',''),p.get('refs'),p.get('likes',0),p.get('dislikes',0),p.get('score',0)))
   try: db.execute('INSERT OR REPLACE INTO posts_fts(rowid,text,author) VALUES (?,?,?)',(i,p.get('text',''),p.get('author','')))
   except: pass
   last=i; added+=1
  db.commit()
  if len(items)<int(args.get('limit',100)): break
  time.sleep(.3)
 total=db.execute('SELECT COUNT(*) FROM posts').fetchone()[0]; db.close(); return {'added':added,'last_id':last,'total':total}