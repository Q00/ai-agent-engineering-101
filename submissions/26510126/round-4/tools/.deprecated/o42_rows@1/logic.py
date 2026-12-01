import json
from pathlib import Path
def run(args,kit):
 d=json.loads(Path('test_checkout_snapshot.json').read_text());o=int(args.get('offset',0));n=min(10,int(args.get('limit',5)));return [{'i':i,'from':r.get('from'),'text':r.get('text'),'label':d['labels'].get(str(i))} for i,r in enumerate(d['rows']) if o<=i<o+n]
