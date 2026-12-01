import json

def run(args,kit):
 with open('test_compare_signing.json',encoding='utf-8') as f: data=json.load(f)
 rows=data.get('rows',[]) if isinstance(data,dict) else data
 if args.get('missing'): return [r for r in rows if r.get('live',{}).get('ok') is True and not r.get('candidate',{}).get('payload')]
 indices=set(args.get('indices',[]))
 return [r for r in rows if r['index'] in indices or r.get('live',{}).get('ok') is False or r.get('candidate',{}).get('ok') is False]
