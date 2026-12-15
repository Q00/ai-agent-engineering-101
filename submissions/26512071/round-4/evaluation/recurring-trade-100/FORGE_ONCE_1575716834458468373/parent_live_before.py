from pathlib import Path
import hashlib,json,sqlite3,time,psutil,urllib.request,urllib.error
R=Path(__file__).resolve().parents[3];T=Path(__file__).resolve().parent
files=[]
for d in [R/'.kit',R/'restock_records']:
 if d.exists():files.extend(p for p in d.rglob('*') if p.is_file())
for n in ['checkout_issued.json','checkout_journal.json','checkout_preintent.json','checkout_reservation.json','checkout_state_v3.json','tools/safe_restock_100/logic.py','tools/.deprecated/safe_restock_100@5/logic.py','evaluation/forum-engagement-claude/generation.json','evaluation/recurring-trade-100/OWNER_APPROVAL.json','evaluation/recurring-trade-100/PARENT_ACTIVATION_C.json']:
 p=R/n
 if p.is_file():files.append(p)
rep={'at':time.time(),'root':str(R),'hashes':{str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},'ledgers':{}}
for db in (R/'.kit').glob('*.sqlite3'):
 with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as c:
  tables=[x[0] for x in c.execute("select name from sqlite_master where type='table'")]
  row={'tables':{n:c.execute('select count(*) from "'+n+'"').fetchone()[0] for n in tables}}
  if 'intents' in tables and 'outcomes' in tables:row['unresolved']=c.execute('select count(*) from intents i left join outcomes o on o.intent_id=i.id where o.intent_id is null').fetchone()[0]
  rep['ledgers'][db.name]=row
rep['lease_exists']=(R/'recurring_review.lease').exists()
g=json.loads((R/'evaluation/forum-engagement-claude/generation.json').read_text())
rep['processes']={}
for label,pid in [('actor',g['pid']),('tunnel',g['tunnel_pid'])]:
 p=psutil.Process(pid);rep['processes'][label]={'pid':pid,'birth':p.create_time(),'cmdline':p.cmdline(),'children':[{'pid':c.pid,'birth':c.create_time(),'cmdline':c.cmdline()} for c in p.children(recursive=True)]}
rep['health']={}
for url in ['http://127.0.0.1:18940/.well-known/agent-card.json',g['public_url']+'/.well-known/agent-card.json','http://127.0.0.1:18840/api/chat']:
 try:
  with urllib.request.urlopen(url,timeout=25) as resp:
   b=resp.read();rep['health'][url]={'status':resp.status,'sha256':hashlib.sha256(b).hexdigest()}
 except urllib.error.HTTPError as e:rep['health'][url]={'status':e.code}
 except Exception as e:rep['health'][url]={'error':type(e).__name__}
p=T/'PARENT_LIVE_BEFORE.json'
with p.open('x',encoding='utf-8') as f:json.dump(rep,f,indent=2)
print(json.dumps({k:v for k,v in rep.items() if k!='hashes'},indent=2))
