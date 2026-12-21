import sqlite3

def run(args,kit):
 c=sqlite3.connect('file:data/forum.db?mode=ro',uri=True);c.row_factory=sqlite3.Row
 terms=args.get('terms',[]); authors=args.get('authors',[]); clauses=[]; vals=[]
 for t in terms: clauses.append('text LIKE ?');vals.append('%'+t+'%')
 for thread in args.get('threads',[]):
  clauses.append('(thread=? OR id=?)'); vals.extend([str(thread),str(thread)])
 for a in authors:
  if args.get('author_prefix'): clauses.append('author LIKE ?');vals.append(a+'-%')
  else: clauses.append('author=?');vals.append(a)
 if not clauses: return {'posts':[]}
 vals.append(min(30,int(args.get('limit',15))))
 role=args.get('role','buyer')
 if role not in ('buyer','shop'): raise ValueError('invalid role')
 rows=c.execute("SELECT id,ts,author,thread,text FROM posts WHERE role=? AND ("+' OR '.join(clauses)+") ORDER BY id DESC LIMIT ?",[role]+vals).fetchall()
 return {'posts':[dict(r) for r in rows]}
