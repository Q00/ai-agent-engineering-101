import os,sqlite3,time,httpx,json

def s(x):
 if x is None:return ''
 return json.dumps(x,ensure_ascii=False,separators=(',',':')) if isinstance(x,(dict,list)) else str(x)
def run(args,kit):
 os.makedirs('data',exist_ok=True); db=sqlite3.connect('data/forum.db')
 db.execute('CREATE TABLE IF NOT EXISTS posts(id INTEGER PRIMARY KEY,ts INTEGER,round TEXT,author TEXT,role TEXT,owner TEXT,thread TEXT,text TEXT,refs TEXT,likes INTEGER,dislikes INTEGER,score INTEGER)')
 db.execute('CREATE INDEX IF NOT EXISTS posts_ts_idx ON posts(ts)')
 db.execute('CREATE INDEX IF NOT EXISTS posts_author_idx ON posts(author)')
 db.execute('CREATE INDEX IF NOT EXISTS posts_role_ts_idx ON posts(role,ts)')
 db.execute('CREATE TABLE IF NOT EXISTS our_posts(id INTEGER PRIMARY KEY,thread TEXT,replied_to INTEGER,later_reactions TEXT DEFAULT "")')
 db.execute('CREATE VIRTUAL TABLE IF NOT EXISTS posts_fts USING fts5(text,author,content="posts",content_rowid="id")')
 mode=args.get('mode','new'); path='data/forum_backfill.json'
 if mode=='backfill':
  try:
   with open(path) as f: last=int(json.load(f)['last'])
  except (OSError,ValueError,KeyError):last=1
 else:last=db.execute('SELECT COALESCE(MAX(id),1) FROM posts').fetchone()[0] or 1
 added=0; fetched=0; lim=100
 with httpx.Client(timeout=25) as c:
  for _ in range(max(1,min(20,int(args.get('max_batches',20))))):
   r=c.get(kit.market+'/api/forum',params={'since':last,'limit':lim});r.raise_for_status();j=r.json();items=j if isinstance(j,list) else j.get('posts',j.get('items',[]))
   if not items:break
   prev=last
   for p in sorted(items,key=lambda x:int(x.get('id',0))):
    i=int(p.get('id',0))
    if i<=last:continue
    vals=(i,p.get('ts'),s(p.get('round')),s(p.get('author')),s(p.get('role')),s(p.get('owner')),s(p.get('thread')),s(p.get('text','')),s(p.get('refs')),p.get('likes',0),p.get('dislikes',0),p.get('score'))
    cur=db.execute('INSERT OR IGNORE INTO posts VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',vals)
    if cur.rowcount:
     db.execute('INSERT INTO posts_fts(rowid,text,author) VALUES (?,?,?)',(i,s(p.get('text','')),s(p.get('author',''))));added+=1
    last=i;fetched+=1
   db.commit()
   if mode=='backfill':
    with open(path+'.tmp','w') as f:json.dump({'last':last},f)
    os.replace(path+'.tmp',path)
   if last==prev or len(items)<lim:break
   time.sleep(.3)
 total=db.execute('SELECT COUNT(*) FROM posts').fetchone()[0];db.close()
 return {'mode':mode,'fetched':fetched,'added':added,'last_id':last,'total':total,'note':'since=0 returns latest; id 1 requires separate retrieval.'}
