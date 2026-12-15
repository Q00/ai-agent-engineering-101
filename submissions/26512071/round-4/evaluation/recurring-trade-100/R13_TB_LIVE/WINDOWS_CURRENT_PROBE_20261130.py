"""Task-local read-only Windows evidence. Never reads private key/capture bodies."""
import sys,json,datetime,hashlib,os,platform,importlib.util
from pathlib import Path
sys.path.append('C:/Users/qkrgk/AppData/Local/hermes/hermes-agent/venv/Lib/site-packages')
import psutil
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import PARENT_NEXT_WINDOW_RUN as w
out={'observed_at':datetime.datetime.now().astimezone().isoformat(),'root':str(w.ROOT),'root_exists':w.ROOT.is_dir(),'python':sys.executable,'python_version':platform.python_version(),'ledger':w.db_status(),'script_sha256':w.sha(HERE/'PARENT_NEXT_WINDOW_RUN.py'),'source_manifest_sha256':w.transport.source_manifest_sha(),'control_pin_problems':w.pin_problems(json.loads(w.CONTROL.read_bytes())),'claim_exists':w.CLAIM.exists()}
import sqlite3
c=sqlite3.connect(w.transport.DB_PATH.as_uri()+'?mode=ro',uri=True)
try:
 out['db']={'path':str(w.transport.DB_PATH),'init_ids':[x[0] for x in c.execute('select init_id from authority')],'batch_hold_count':c.execute('select count(*) from batch_hold_receipts').fetchone()[0]}
finally:c.close()
for name,url in [('official_restock',w.MARKET+'/api/restock'),('public_card',w.CARD_URL)]:
 try:
  v=w.http_json(url,timeout=25)
  out[name]=v if name=='official_restock' else {k:v.get(k) for k in ['name','url','maintenance','products','version']}
 except Exception as e:out[name]={'error_class':type(e).__name__,'error':str(e)[:200]}
out['actors']=[]
for p in psutil.process_iter(['pid','ppid','create_time','name','cmdline','cwd']):
 try:
  x=p.info; args=x.get('cmdline') or []; text=' '.join(args)
  if p.pid==os.getpid() or not any(s in text for s in ['decision_transport_launch.py','round4','round-4','cloudflared']):continue
  if (x.get('name')or'').lower() not in ['python.exe','pythonw.exe','cloudflared.exe','node.exe']:continue
  safe=[];hide=False
  for a in args:
   if hide:safe.append('[REDACTED]');hide=False;continue
   if any(s in a.lower() for s in ['token','jwt','secret','claim-code','private-key']):safe.append('[REDACTED_OPTION]');hide='=' not in a;continue
   safe.append(a)
  out['actors'].append({**{k:x[k] for k in ['pid','ppid','create_time','name','cwd']},'cmdline':safe})
 except (psutil.AccessDenied,psutil.NoSuchProcess):pass
for f in ['PARENT_HOLD_OWNER_AMENDMENT.json','PARENT_USER_AMENDMENT.json','HOLD_EXECUTION_APPROVAL_TEMPLATE.false.json','PARENT_NEXT_WINDOW_CONTROL.json']:
 p=HERE/f
 out.setdefault('authority_files',{})[f]={'exists':p.exists(),'sha256':w.sha(p) if p.exists() else None}
for p in [w.ROOT/'.venv/Scripts/python.exe',w.ROOT.parents[2]/'.venv/Scripts/python.exe']:
 if p.exists():out.setdefault('venv_python',[]).append(str(p))
(HERE/'WINDOWS_CURRENT_STATUS_20261130.json').write_text(json.dumps(out,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
print(json.dumps(out,ensure_ascii=False,default=str))
