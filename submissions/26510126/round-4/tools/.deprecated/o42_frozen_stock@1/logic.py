import json
from pathlib import Path
def run(args,kit):
 d=json.loads(Path('test_checkout_snapshot.json').read_text()); inv=d['inventory']; units=inv.get('units',[]); o=int(args.get('offset',0)); n=min(10,int(args.get('limit',5))); return {'frozen_at':d['frozen_at'],'count':len(units),'units':units[o:o+n], 'locks':d['locks'],'held':d['held']}
