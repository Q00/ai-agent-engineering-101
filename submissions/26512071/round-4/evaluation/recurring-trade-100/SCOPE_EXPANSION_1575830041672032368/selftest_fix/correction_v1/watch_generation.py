"""Read-only generation-completion observer; never calls the model or tools."""
import pathlib,json,time,hashlib
NS=pathlib.Path(__file__).resolve().parent
STAGE=NS.parents[1]
ROOT=STAGE.parents[2]
completion=STAGE/'gate_state/live/correction/completion.json'
deadline=time.monotonic()+1200
while time.monotonic()<deadline:
 if completion.exists():
  try:
   data=json.loads(completion.read_text(encoding='utf-8'))
  except(ValueError,OSError):
   time.sleep(2);continue
  tool=ROOT/'tools/scope_restock_100a'
  hashes={n:hashlib.sha256((tool/n).read_bytes()).hexdigest()if(tool/n).is_file()else None for n in ['logic.py','permission.yml','test.py','forge.json']}
  result={'observer_only':True,'slot':'correction','completion_sha256':hashlib.sha256(completion.read_bytes()).hexdigest(),'result':data.get('result'),'exception':data.get('exception'),'installed_sha256':hashes,'checked_at':time.time(),'production_execution_not_inferred':True}
  (NS/'MAIN_GENERATION_COMPLETION_OBSERVED_after_schema_repair.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False));break
 time.sleep(3)
else:
 result={'observer_only':True,'slot':'correction','outcome':'NO_COMPLETION_WITHIN_OBSERVER_DEADLINE','checked_at':time.time(),'do_not_resend_without_reconciliation':True}
 (NS/'MAIN_GENERATION_COMPLETION_OBSERVED_after_schema_repair.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))
