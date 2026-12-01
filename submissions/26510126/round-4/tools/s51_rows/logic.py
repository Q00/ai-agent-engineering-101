import json
from pathlib import Path
def run(args,kit):
 d=json.loads(Path('test_compare_signing.json').read_text()); return [{'i':i,'text':d['rows'][i]['text'],'reply':d['rows'][i]['candidate'].get('reply')} for i in args.get('ids',[]) if i<len(d['rows'])]