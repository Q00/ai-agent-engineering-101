"""Parent orchestration only: freeze exact inputs; never edit/activate live runtime."""
from pathlib import Path
import hashlib,json,shutil,psutil,time
R=Path(__file__).resolve().parents[2]; T=Path(__file__).with_name('DEMAND_FIRST_20261127')
T.mkdir(exist_ok=False); (T/'candidate').mkdir(); (T/'before').mkdir()
files=['recurring_trade_runtime.py','recurring_trade_guard.py','restock_price_integration.py','market_runtime.py','ops_memory.py','evaluation/recurring-trade-100/RECURRING_CONSUMER.py','evaluation/recurring-trade-100/test_c2_vertical.py','evaluation/recurring-trade-100/test_opus_facts_01.py','evaluation/recurring-trade-100/test_recurring_trade_guard.py','evaluation/recurring-trade-100/c2_worker_shim.py','evaluation/recurring-trade-100/PARENT_RELEASE_URGENT.json','evaluation/recurring-trade-100/PARENT_ACTIVATION_C.json','evaluation/recurring-trade-100/OWNER_APPROVAL.json','evaluation/recurring-trade-100/ACTIVATION_APPLIED.json','tools/safe_restock_100/logic.py','tools/safe_restock_100/permission.yml','tools/.deprecated/safe_restock_100@5/logic.py']
hashes={}
for n in files:
 p=R/n; b=p.read_bytes(); q=T/'before'/n; q.parent.mkdir(parents=True,exist_ok=True); q.write_bytes(b); hashes[n]=hashlib.sha256(b).hexdigest()
shutil.copy2(R/'recurring_trade_runtime.py',T/'candidate/recurring_trade_runtime.py')
(T/'BASELINE.json').write_text(json.dumps({'at':time.time(),'files':hashes},indent=2))
procs=[]
for p in psutil.process_iter(['pid','name','cmdline','create_time','cwd']):
 try:
  cmd=' '.join(p.info['cmdline'] or [])
  if 'claude' in (p.info['name'] or '').lower() and (' --model' in cmd or ' -p ' in cmd):
   procs.append({'pid':p.pid,'birth':p.info['create_time'],'cwd':p.info['cwd'],'command_scope': 'Round4' if 'round4' in cmd.lower() else 'other_or_desktop','model_flag':'claude-opus-5-5' in cmd})
 except (psutil.AccessDenied,psutil.NoSuchProcess):pass
(T/'WRITER_PREFLIGHT.json').write_text(json.dumps({'checked_at':time.time(),'writers':procs,'overnight_job':'4e07fb695f94 paused verified','live_actor_preserved':[56540,64140],'edit_scope':'candidate only; live runtime and all release bytes untouched'},indent=2))
print(json.dumps({'task':str(T),'frozen_files':len(files),'writer_preflight':procs}))
