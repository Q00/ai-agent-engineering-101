import sqlite3

def run(args,kit):
 c=sqlite3.connect('file:data/forum.db?mode=ro',uri=True);c.row_factory=sqlite3.Row
 terms=args.get('terms',[]); authors=args.get('authors',[]); clauses=[]; vals=[]
 for t in terms: clauses.append('text LIKE ?');vals.append('%'+t+'%')
 for a in authors: clauses.append('author=?');vals.append(a)
 if not clauses: return {'posts':[]}
 vals.append(min(30,int(args.get('limit',15))))
 rows=c.execute("SELECT id,ts,author,thread,text FROM posts WHERE role='buyer' AND ("+' OR '.join(clauses)+") ORDER BY id DESC LIMIT ?",vals).fetchall()
 return {'posts':[dict(r) for r in rows]}
