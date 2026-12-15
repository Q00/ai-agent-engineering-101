from pathlib import Path
import ast,hashlib,json,time,psutil,subprocess,os
T=Path(__file__).resolve().parent;R=T.parents[2]
def h(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def constants(p):
 out={}
 for n in ast.parse(Path(p).read_text(encoding='utf-8')).body:
  if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name):
   try:out[n.targets[0].id]=ast.literal_eval(n.value)
   except (ValueError,TypeError):pass
 return out
wrapper=R/'tools/demand_quote_guard_100';v=constants(R/'tools/safe_restock_100/logic.py');w=constants(wrapper/'logic.py')
for k in ('ARCHIVE','EXPECTED','OLD','NEW'):assert w[k]==v[k]
raw=(R/w['ARCHIVE']).read_bytes();assert hashlib.sha256(raw).hexdigest()==w['EXPECTED']
src=raw.decode('utf-8').replace('\r\n','\n');assert src.count(w['A'])==src.count(w['OLD'])==1
native8=src.replace(w['OLD'],w['NEW'],1);new=native8.replace(w['A'],w['A']+w['B'],1)
assert new.replace(w['B'],'',1)==native8
assert w['B']==" w=_gate(sku,N,prior,er,u,total,qid,deadline)\n if w:return fail(w)\n"
assert w['HELPER']=='conditional_restock.py' and w['HELPER_SHA']==h(T/'candidate/conditional_restock.py')
adm=json.loads((T/'gate_state/live/admission.json').read_text());done=json.loads((T/'gate_state/live/completion.json').read_text());f=json.loads((wrapper/'forge.json').read_text())
for key,n in [('logic_sha256','logic.py'),('test_sha256','test.py')]:
 assert hashlib.sha256((wrapper/n).read_bytes().replace(b'\r\n',b'\n')).hexdigest()==adm[key]
for n,sha in f['sha256'].items():assert sha==h(wrapper/n)==done['installed_sha256'][n]
freeze=json.loads((T/'PARENT_FROZEN.json').read_text());pre=json.loads((T/'PARENT_LIVE_BEFORE.json').read_text());excluded=['evaluation/forum-engagement-claude/generation.json']
checks=dict(freeze)
for rel,sha in pre['hashes'].items():
 if rel.replace('\\','/') not in excluded:checks[str(R/rel)]=sha
changed={p:{'before':sha,'after':h(p) if Path(p).exists() else None} for p,sha in checks.items() if not Path(p).exists() or h(p)!=sha}
assert not changed,changed
g=json.loads((R/'evaluation/forum-engagement-claude/generation.json').read_text());processes={}
for label,pid,birth in [('actor',g['pid'],g['created']),('tunnel',g['tunnel_pid'],g['tunnel_birth'])]:
 p=psutil.Process(pid);assert abs(p.create_time()-birth)<.01;processes[label]={'pid':pid,'birth':p.create_time(),'cmdline':p.cmdline()}
assert not (T/'PARENT_RUN_ACCEPTANCE.json').exists()
rep={'at':time.time(),'native_archive_raw_sha256':h(R/w['ARCHIVE']),'native_v8_raw_sha256':h(R/'tools/safe_restock_100/logic.py'),'wrapper_raw_sha256':h(wrapper/'logic.py'),'wrapper_normalized_sha256':adm['logic_sha256'],'input_to_installed_newline_only_match':True,'archive_native8_only_added_gate_at_unique_anchor':True,'native_pay_confirm_and_all_other_original_bytes_unchanged':True,'helper_sha256':w['HELPER_SHA'],'frozen_target_count':len(checks),'frozen_changed':changed,'financial_init_approval_checkout_frozen_unchanged':True,'production_candidate_installed':False,'run_acceptance_file_absent':True,'processes':processes,'public_url':g['public_url']}
(T/'PARENT_STATIC_FROZEN_AUDIT.json').open('x',encoding='utf-8').write(json.dumps(rep,indent=2));print(json.dumps(rep,indent=2))
