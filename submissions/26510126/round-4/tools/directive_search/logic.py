import json
from pathlib import Path
def run(args,kit):
 term=str(args.get('term','')); files=['test_directive_search.jsonl'] if kit.testing else ['logs/talk.jsonl','logs/nudges.jsonl','logs/agents.jsonl','notes.md','logs/app.jsonl']
 out=[]
 for f in files:
  p=Path(f)
  if p.exists():
   for n,line in enumerate(p.read_text(errors='replace').splitlines(),1):
    if term and term in line: out.append({'file':f,'line':n,'text':line[:5000]})
 return {'matches':out[-20:]}
