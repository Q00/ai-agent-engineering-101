import json
from pathlib import Path
def run(args,kit):
 wanted=set(args.get('lines',[304,305])); rows=[]
 with Path('logs/talk.jsonl').open(encoding='utf-8') as f:
  for i,line in enumerate(f,1):
   if i in wanted:
    try: rows.append({'line':i,'record':json.loads(line)})
    except ValueError: rows.append({'line':i,'raw':line})
 return {'rows':rows}
