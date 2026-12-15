"""Seal checkpoint evidence and unresolved gates; no operational writes."""
import datetime,hashlib,json,subprocess,sys,urllib.request
from pathlib import Path
S=Path(__file__).resolve().parent; ROOT=S.parents[2]
sys.path[:0]=[str(S),str(ROOT)]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(n):return json.loads((S/n).read_text(encoding='utf-8'))
verified=read('PARENT_FINAL_VERIFICATION.json'); assert verified['engineering_checkpoint_verified']
workers={}
for n in ['engineering','correction','finalize']:
 p=S/('opus-'+n+'.stream.jsonl');rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines()]
 models=sorted({j['message']['model'] for j in rows if j.get('type')=='assistant' and j.get('message',{}).get('model')})
 result=next((j for j in reversed(rows) if j.get('type')=='result'),{})
 workers[n]={'actual_assistant_models':models,'exact_model_verified':models==['claude-opus-5-5'],'result_subtype':result.get('subtype'),'num_turns':result.get('num_turns'),'session_id':result.get('session_id'),'stream_sha256':sha(p)}
assert all(w['exact_model_verified'] for w in workers.values())
# Read actual actor identities, never command lines or secrets.
ps=subprocess.run(['powershell.exe','-NoProfile','-Command','Get-CimInstance Win32_Process -Filter "ProcessId=68156 OR ProcessId=51876" | Select-Object ProcessId,ParentProcessId,CreationDate | ConvertTo-Json -Compress'],capture_output=True,text=True,check=True)
actors=json.loads(ps.stdout); assert {p['ProcessId'] for p in actors}=={68156,51876}
gen=json.loads((ROOT/'evaluation/forum-engagement-claude/generation.json').read_text(encoding='utf-8'));assert gen['pid']==68156 and gen['tunnel_pid']==51876
url=gen['public_url']+'/.well-known/agent-card.json'
with urllib.request.urlopen(url,timeout=30) as r: raw=r.read();health={'url':url,'status':r.status,'sha256':hashlib.sha256(raw).hexdigest(),'at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
(S/'market_facts/final_own_card.json').write_bytes(raw)
rec=read('ENGINEERING_RECEIPT.json')
core=list(rec['staged_files'])
parent=['capture_baseline.py','collect_market_facts.py','parent_boundary_probes.py','parent_verify.py','make_parent_packet.py','seal_final.py','PARENT_COMMAND_PACKET.json','PARENT_LAUNCH_APPROVAL_TEMPLATE.json','SOURCE_BASELINE.json','APPROVAL.json','CONSTRAINTS.json','OWNER_SCOPE_AMENDMENT.json','PARENT_FINAL_VERIFICATION.json','PARENT_FINAL_TESTS.txt','PARENT_STALE_MANIFEST_REJECTION.json','PARENT_BOUNDARY_PROBES_RED.json','PARENT_BOUNDARY_PROBES.json','PARENT_CHECK_ONLY_FINAL.json','PARENT_FINAL_PREFLIGHT.stdout.json']
manifest={'schema':'scope-checkpoint-source-dependency-manifest-v1','stage_sources':{n:sha(S/n) for n in core+parent if (S/n).is_file()},'live_dependencies':{n:sha(ROOT/n) for n in read('SOURCE_BASELINE.json')['files']},'frozen_dependencies':__import__('scope_routing').DEPENDENCIES,'official_business_artifact':None}
(S/'FINAL_SOURCE_MANIFEST.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
correction={'schema':'parent-accepted-engineering-correction-v1','authors':workers,'artifact_acceptance':'independent tests pass; engineering source checkpoint only','parent_role':'independent adversarial probes, test execution, factual receipt metadata recovery and command transport only','counterexamples_fixed':['2-second aligned-slot boundary admission','valid catalog SKU not selected by trusted AI decision','explicit life condition dropped on goods/null expiry','unknown kind/current grade missing'],'safety_source_parent_authored':False,'accepted_for_execution':False}
(S/'CORRECTION_RECEIPT.json').write_text(json.dumps(correction,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
receipt={'schema':'scope-expansion-first-stage-final-v1','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'stage':str(S),'engineering_checkpoint_verified':True,'overall_task_complete':False,'execution_accepted':False,'live_applied':False,'tests':verified,'workers':workers,'actual_migration_copy_proof':read('MIGRATION_COPY_PROOF.json'),'operational_preservation':{'actors':actors,'generation_pid':gen['pid'],'public_health':health,'root_changed_files':verified['source_changed_since_early_baseline'],'same_init_and_spend':verified['ledger']},'next_gate':'PARENT_COMMAND_PACKET.json:next_owned_engineering (code only, not started); NEXT_OWNED_INTEGRATION_BRIEF.md','official_market_generation':{'completed':False,'blocker':'Authenticated official model exists only inside current preserved actor; no independent direct output path used, no token extraction/new join. Current source gate needs parent-owned actor/application plus bounded raw-source context transport and owned decision consumer integration. Old exhausted gate is not reopened.','new_gate':{'original_admitted':0,'correction_admitted':0,'max_original':1,'max_separately_accepted_correction':1},'brief':'MARKET_GENERATION_BRIEF_scope_restock_100a.md'},'missing_acceptance':['actual market AI demand classification/exact catalog SKU/price decision','server-owned official decision writer and four-root-module staged runtime integration','native newSKU checkout/current certificate cost/price registration','officially forged newname wrapper and actual SDK/FakeRPC same-authquote/pay/confirm positive','parent reviewed apply/activation/deployment/trade'],'no_live_money_JWT_reservation_restart_cron_or_db_migration':True,'source_manifest_sha256':sha(S/'FINAL_SOURCE_MANIFEST.json')}
(S/'FINAL_RECEIPT.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print(json.dumps({'engineering_checkpoint_verified':True,'overall_task_complete':False,'tests':verified['tests_run'],'distinct':verified['distinct_test_ids'],'remaining_wei':verified['ledger']['remaining_wei'],'unresolved':verified['ledger']['unresolved'],'actors':actors,'public_http':health['status'],'final_receipt':str(S/'FINAL_RECEIPT.json'),'next_gate':receipt['next_gate']},ensure_ascii=False,indent=2))
