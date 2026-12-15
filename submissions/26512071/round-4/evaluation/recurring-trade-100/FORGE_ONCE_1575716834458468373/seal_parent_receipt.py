from pathlib import Path
import json,hashlib,time,collections,subprocess,os
T=Path(__file__).resolve().parent;R=T.parents[2]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
writers=[]
for name in ['opus','correction']:
 es=[]
 for line in (T/(name+'.stream.jsonl')).read_text(encoding='utf-8').splitlines():
  try:es.append(json.loads(line))
  except ValueError:pass
 models=sorted({x.get('message',{}).get('model') for x in es if x.get('type')=='assistant'})
 assert models==['claude-opus-5-5'],models
 assert not any(x.get('type')=='model_refusal_fallback' or x.get('subtype')=='model_refusal_fallback' for x in es)
 result=[x for x in es if x.get('type')=='result'][-1]
 assert result['subtype']=='error_max_turns'
 writes=[b['input'].get('file_path') for x in es for b in x.get('message',{}).get('content',[]) if isinstance(b,dict) and b.get('type')=='tool_use' and b.get('name') in ('Write','Edit')]
 assert all(p and Path(p).resolve().is_relative_to(T.resolve()) for p in writes),writes
 writers.append({'stage':name,'actual_models':models,'session':result['session_id'],'subtype':result['subtype'],'num_turns':result['num_turns'],'cost_usd':result['total_cost_usd'],'write_edit_task_only':True,'result_not_success':True})
state=T/'gate_state/live';adm=json.loads((state/'admission.json').read_text());done=json.loads((state/'completion.json').read_text())
denied=[json.loads(p.read_text()) for p in (state/'denied').glob('*.json')]
probe=json.loads((T/'PARENT_LIVE_CAP_PROBE.json').read_text())
assert len(denied)==4
assert len(probe['new_parent_probe_denied_events'])==3
marker=json.loads((T/'logs/gate_marker.json').read_text());t0=marker['at']
sdk=[]
for line in (R/'logs/forge.jsonl').read_text(encoding='utf-8').splitlines():
 try:e=json.loads(line)
 except ValueError:continue
 if e.get('ts',0)>=int(t0):sdk.append(e)
assert len(sdk)==1 and sdk[0]['tool']=='demand_quote_guard_100' and sdk[0]['passed'] is True
fixture=json.loads((T/'PARENT_FINAL_EXECUTION.json').read_text());assert all(x['rc']==0 for x in fixture['execution'])
stat=json.loads((T/'PARENT_STATIC_FROZEN_AUDIT.json').read_text());assert not stat['frozen_changed']
# Fresh live cap report, written only to task evidence.
p=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-I',str(T/'verify_gate_state.py')],cwd=R,stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding='utf-8',timeout=30)
assert p.returncode==0
(T/'PARENT_GATE_FINAL.json').open('x',encoding='utf-8').write(p.stdout)
gate=json.loads(p.stdout);assert gate['gate']['run_accepted'] is False and gate['gate']['state']=='COMPLETED'
source_manifest={'candidate':{p.name:sha(p) for p in (T/'candidate').glob('*.py')},'owned_task_code':{str(p.relative_to(T)):sha(p) for p in T.rglob('*.py') if 'tmp' not in p.relative_to(T).parts and '__pycache__' not in p.parts},'official_wrapper':json.loads((T/'logs/OFFICIAL_FORGE_RECEIPT.json').read_text()),'sdk':{'agent_kit.py':sha(R.parents[2]/'scripts/round4/agent_kit.py')},'generated_at':time.time()}
(T/'PARENT_FINAL_SOURCE_MANIFEST.json').open('x',encoding='utf-8').write(json.dumps(source_manifest,indent=2))
suites=json.loads((T/'SUITES.json').read_text())
rep={'stage':T.name,'status':'GENERATION_GATE_AND_OFFICIAL_NATIVE_POSITIVE_VERIFIED_PARENT_RELEASE_PENDING','at':time.time(),'authors':writers,'actor':stat['processes']['actor'],'tunnel':stat['processes']['tunnel'],'public_url':stat['public_url'],'generation_gate':{'actual_admitted_original_forge_count':1,'official_sdk_forge_events':len(sdk),'official_sdk_test_passed':True,'denied_events_total':len(denied),'model_pre_admission_denied_events':1,'denial_reason':'permission_not_exact: model supplied extra handles=[]','independent_parent_denied_probes':3,'denied_reasons':dict(collections.Counter(e['reason'] for e in denied)),'cap_stays_consumed':True,'parent_run_acceptance_absent':True,'live_new_tool_execution_closed':True},'wrapper':source_manifest['official_wrapper'],'provenance':'Official market Mind generated source; source payload SHA matches installed bytes after only CRLF->LF normalization. Parent authored test fixtures only, not business wrapper.','tests':{'gate_sdk_multiprocess':{'passed':10,'failed':0,'parent_receipt':'PARENT_GATE.stderr.txt'},'official_source_native_worker':{'passed':11,'failed':0,'receipt':'PARENT_FINAL_official_native11.stderr.txt'},'independent_signed_raw_and_malformed_quote':{'passed':2,'failed':0,'malformed_subcases':9,'receipt':'PARENT_FINAL_parent_native_supplement2.stdout.txt'},'owned_quote_gate_seam':{'passed':17,'failed':0,'boundary':'human seam harness, NOT official source positive','receipt':'PARENT_INDEPENDENT_BASELINE.json'},'guard27':{'passed':27,'failed':0,'receipt':'PARENT_INDEPENDENT_BASELINE.json'},'affected35_baseline':{'executed':35,'failed':2,'reason':'preexisting mutable signed-sold-journal fixtures','receipt':'SUITES.json'},'affected35_candidate':{'executed':35,'failed':3,'new_failure':'historical ACTIVATE_URGENT producer does not supply conditional dependency pins','receipt':'SUITES.json'},'release_frozen_checkonly':{'returncode':0,'actual_frozen_targets':89,'drift':0,'receipt':'PARENT_FINAL_release_checkonly.stdout.txt'},'release_mutation0':{'passed':7,'failed':0,'before_official_forge':True,'scope':'actual source/financial/init/approval/checkout snapshot; tamper/missing in-memory, copy/write forbidden','receipt':'PARENT_APPLY_MUTATION0_V2.stderr.txt'}},'source_unchanged':'89 frozen targets unchanged; includes financial ledgers/init/approval/checkout/native originals; only authorized generation.json identity changed outside new tool/stage','applied_production_candidate':False,'parent_run_pin_written':False,'live_money_jwt_checkout_diagnostic':False,'cron_touched':False,'remaining_parent_only':['Read back exact actor43704/birth1795753323.085732 and original tunnel51876/birth1795607309.4914808/publicURL','Review immutable actual wrapper/candidate/SDK dependency hashes and independent receipts','Before any production release, migrate activation producer to supply conditional_sha256/conditional_logic_sha256 and other candidate pins; supplement old mutable signed-sold fixtures with immutable exact-authority cases; rerun affected35','Only parent may apply production candidate, issue accepted run pin, activate signer and restore existing acquisition cron; none performed here'],'completion_consumer':'Parent agent receives this receipt; do not repeat forge or replace actor.'}
(T/'FINAL_PARENT_RECEIPT.json').open('x',encoding='utf-8').write(json.dumps(rep,ensure_ascii=False,indent=2))
print(json.dumps({'status':rep['status'],'gate':rep['generation_gate'],'author_status':[x['subtype'] for x in writers],'frozen_targets':89,'receipt':str(T/'FINAL_PARENT_RECEIPT.json')},ensure_ascii=False,indent=2))
