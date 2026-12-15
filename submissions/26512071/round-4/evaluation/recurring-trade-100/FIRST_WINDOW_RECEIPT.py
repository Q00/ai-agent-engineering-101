"""Read-only parent completion consumer for the first operational review; never starts a trade."""
import json,time,pathlib,subprocess,sys
ROOT=pathlib.Path(__file__).resolve().parents[2];HERE=pathlib.Path(__file__).parent
started=time.time();deadline=started+900
seen=set((HERE/'consumer-runs').glob('run-*.json')) if(HERE/'consumer-runs').exists()else set()
while time.time()<deadline:
 files=sorted(set((HERE/'consumer-runs').glob('run-*.json'))-seen,key=lambda p:p.stat().st_mtime)
 if files:
  p=files[-1];run=json.loads(p.read_text());time.sleep(3)
  results=[]
  for f in sorted((ROOT/'restock_records').glob('restock_result_*.json')):
   row=json.loads(f.read_text());results.append({'file':f.name,'state':row.get('state'),'tx_hash':row.get('tx_hash'),'unit':(row.get('unit')or{}).get('unit')})
  proof={'consumer_run':p.name,'exit':run.get('exit'),'review':run.get('stdout'),'native_results':results,'observed_at':time.time()}
  (HERE/'FIRST_OPERATIONAL_WINDOW_RECEIPT.json').write_text(json.dumps(proof,indent=2));print(json.dumps(proof));sys.exit(0)
 time.sleep(5)
print(json.dumps({'status':'NO_OPERATIONAL_REVIEW_OBSERVED_WITHIN_900S','started_at':started}));sys.exit(2)
