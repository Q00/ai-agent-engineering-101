import json
from pathlib import Path
def run(args,kit):
 d=json.loads(Path('test_compare_signing.json').read_text());s=json.loads(Path('test_checkout_snapshot.json').read_text());u={x['unit']:x for x in s['inventory']['units']};rows=d['rows'];rows=[r for r in rows if (r.get('candidate',{}).get('payload') or r.get('live',{}).get('payload'))] if args.get('signed') else rows
 o=int(args.get('offset',0));n=int(args.get('limit',10));return {'total':len(rows),'rows':[{'index':r['index'],'text':r['text'],'label':r['label'],'history':r['history'],'candidate':r.get('candidate'),'live':r.get('live'),'unit':u.get((r.get('candidate',{}).get('payload') or {}).get('unit'))} for r in rows[o:o+n]]}
