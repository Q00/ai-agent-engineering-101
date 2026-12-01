import json
from pathlib import Path
def run(args,kit):
 p=Path('logs/talk.jsonl'); rows=[json.loads(x) for x in p.read_text().splitlines() if x.strip()]; ids=args.get('ids',[]); return [{'i':i,'text':rows[i].get('text')} for i in ids if i<len(rows)]