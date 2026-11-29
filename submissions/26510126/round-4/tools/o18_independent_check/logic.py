import json

def run(args,kit):
 rows=json.load(open('test_o18_independent_check.json'))
 return {'lines':len(rows),'old':[r for r in rows if r.get('old')],'new':[r for r in rows if r.get('new')]}
