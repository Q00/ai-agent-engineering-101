"""Read-only first post-deployment review observer; never starts a review or trade."""
import pathlib,json,time,subprocess,importlib.util
ROOT=pathlib.Path(__file__).resolve().parents[3]
HERE=ROOT/'evaluation/recurring-trade-100'; OUT=pathlib.Path(__file__).parent/'MAIN_FIRST_LIVE_REVIEW.json'
seen={p.name for p in(HERE/'consumer-runs').glob('run-*.json')}; oldnative={p.name for p in(ROOT/'restock_records').glob('restock_result_*.json')};deadline=time.monotonic()+1200
while time.monotonic()<deadline:
 new=sorted((p for p in(HERE/'consumer-runs').glob('run-*.json')if p.name not in seen),key=lambda p:p.stat().st_mtime)
 if new:
  time.sleep(35)
  native=[]
  for p in(ROOT/'restock_records').glob('restock_result_*.json'):
   if p.name in oldnative:continue
   try:x=json.loads(p.read_text());native.append({'file':p.name,'state':x.get('state'),'cycle_id':x.get('cycle_id'),'quote_id':x.get('quote_id'),'tx_hash':x.get('tx_hash')})
   except(ValueError,OSError):native.append({'file':p.name,'state':'UNREADABLE_HOLD'})
  spec=importlib.util.spec_from_file_location('consumer_env',HERE/'RECURRING_CONSUMER.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
  p=subprocess.run([str(ROOT/'.venv/Scripts/python.exe'),str(ROOT/'recurring_trade_runtime.py'),'status'],cwd=ROOT,env=m.child_env(),stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=45)
  try:status=json.loads(p.stdout)
  except ValueError:status={'status_read_error':p.returncode}
  reviews=sorted((HERE/'reviews').glob('*.json'),key=lambda p:p.stat().st_mtime)
  try:review=json.loads(reviews[-1].read_text())if reviews else{}
  except ValueError:review={}
  receipt={'observer_only':True,'consumer_files':[p.name for p in new],'review_outcome':review.get('outcome'),'native_results':native,'activated':status.get('activated'),'remaining_wei':status.get('remaining_wei'),'unresolved':status.get('unresolved'),'status_exit':p.returncode,'checked_at':time.time(),'business_success_not_inferred_from_consumer_exit':True}
  OUT.write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));break
 time.sleep(5)
else:
 receipt={'observer_only':True,'outcome':'NO_NEW_REVIEW_WITHIN_OBSERVATION','checked_at':time.time()};OUT.write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
