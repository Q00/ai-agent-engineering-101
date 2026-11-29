import json,importlib.util

def run(args,kit):
 spec=importlib.util.spec_from_file_location('candidate','tools/o18_candidate/logic.py'); mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 locks=json.load(open('checkout_locks.json')); old=json.load(open('test_o18_replay.json')); labels=json.load(open('test_o18_labels.json')); rows=[]
 for line in open('logs/talk.jsonl'):
  try:z=json.loads(line)
  except ValueError:continue
  if float(z.get('ts',0))<1795867200:continue
  i=len(rows)
  with open('test_o18_candidate_locks.json','w') as f:json.dump(locks,f)
  try:r=mod.run({'text':z.get('text',''),'task_id':'test'},kit); error=None
  except Exception as e:r={};error=str(e)
  rows.append({'index':i,'text':z.get('text',''),'label':labels.get(str(i)),'new':r.get('checkout'),'old':old[i].get('checkout') if i<len(old) else None,'error':error})
 with open('test_o18_candidate_replay.json','w') as f:json.dump(rows,f,ensure_ascii=False,indent=2)
 return {'lines':len(rows),'candidate_checkouts':sum(bool(r['new']) for r in rows),'old_checkouts':sum(bool(r['old']) for r in rows),'errors':[{'index':r['index'],'error':r['error']} for r in rows if r['error']],'candidate_rows':[r for r in rows if r['new']]}
