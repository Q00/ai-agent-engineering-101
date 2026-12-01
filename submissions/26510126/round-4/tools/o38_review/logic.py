import json
from pathlib import Path
def run(args,kit):
 rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip() and float(json.loads(x).get('ts',0))>=1795867200]
 return [{'i':i,'text':rows[i].get('text')} for i in args.get('indices',[]) if i<len(rows)]
