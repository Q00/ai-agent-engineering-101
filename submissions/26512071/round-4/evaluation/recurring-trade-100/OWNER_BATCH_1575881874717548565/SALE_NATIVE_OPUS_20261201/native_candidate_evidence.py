"""Replayable Parent staging evidence. No pricing policy, wallet signing, publication or money authority.
Hashes/HMAC bind Parent's fixed private capture; producer replay, certificate and current-context checks independently
reject self-reported RESULT flags. Native rule and current Model selection remain distinct provenances.
"""
import copy,hashlib,hmac,json,math,sys,time,secrets
from decimal import Decimal
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path[:0]=[str(HERE),str(HERE.parent),str(ROOT)]
import price_snapshot as ps,price_reader as reader,sale_service as ss

SCHEMA='parent-native-stage-evidence-v2'
PROOFS={'PARENT_FRESH_CHAIN_CERT_VERIFICATION.json':'71a754e6adbc258c4f21f2ee0ae162ec3879f4d139433c1978487157642a4840',
        'PARENT_INDEPENDENT_SUPPLIER_BINDING.json':'b12eabed927835e114096bab7a12b0d7f621a1d3e93bd195308f076f08ffb3f1'}
FILES=('price_snapshot.py','price_snapshot_child.py','price_reader.py','frozen/adaptive_price_refresh@4.logic.py')

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def canon(value):return ps.canon(value)
def load(path):return ps.strict_load(str(path))
def require(value,reason):
 if not value:raise ValueError(reason)

def code_hashes():
 require(Path(ps.__file__).resolve()==ROOT/'price_snapshot.py'and Path(reader.__file__).resolve()==ROOT/'price_reader.py'and Path(ss.__file__).resolve()==HERE/'sale_service.py','imported_source_origin_mismatch')
 require(sha(ROOT/'price_reader.py')=='80e10f388b6aabf673e162541ba27d478f50195a8965267bc5592343178ee30f','original_reader_source_changed')
 require(sha(ROOT/'frozen/adaptive_price_refresh@4.logic.py')==ps.SOURCE_SHA256,'original_producer_source_changed')
 paths=[ROOT/p for p in FILES]+[HERE/p for p in ('sale_service.py','sale_native.py','native_offer_approval.py','native_candidate_evidence.py','native_stage_worker.py')]
 return {str(p.relative_to(ROOT)):sha(p)for p in paths}

def cost_proof():
 for name,digest in PROOFS.items():require(sha(HERE.parent/'COST_PROOF'/name)==digest,'acquisition_proof_changed')
 value=load(HERE.parent/'COST_PROOF/PARENT_INDEPENDENT_SUPPLIER_BINDING.json')
 require(value['unit']==ss.UNIT and value['sku']==ss.SKU and value['supplier_ledger_seq']==10126,'acquisition_unit_binding')
 require(Decimal(str(value['acquisition_plus_actual_gas_credits']))==Decimal(str(ss.KNOWN_COST)),'acquisition_amount_binding')
 return dict(PROOFS)

def unit_ok(inv,ctx,now):
 require(isinstance(inv,dict)and isinstance(inv.get('units'),list),'inventory_shape')
 require(inv.get('round')==4,'inventory_round_changed')
 for key in ('root','wallet','shop_url'):
  if key in inv:
   observed=inv[key];expected=ctx[key]
   require(isinstance(observed,str),'inventory_context_shape_'+key)
   require(observed.casefold()==expected.casefold()if key=='wallet'else observed==expected,'foreign_inventory_context_field_'+key)
 units=[u for u in inv['units']if u.get('unit')==ss.UNIT]
 require(len(units)==1,'unit_missing_or_duplicate');u=units[0]
 require(u.get('sku')==ss.SKU and u.get('grade')==ss.GRADE and u.get('kind')=='goods','unit_grade_kind_binding')
 ex=u.get('expires_at')
 require(ex is None or (type(ex)in(int,float)and math.isfinite(ex)and ex>now),'unit_expired')
 require(ss.sn.verify_cert(u,ss.SKU,ctx['name']),'market_certificate_rejected')
 cert=u['cert']['cert']
 require(cert.get('unit')==ss.UNIT and cert.get('sku')==ss.SKU and cert.get('grade')=='C'and cert.get('kind')=='goods','certificate_claim_binding')
 return u

def own_aliases(ctx):
 root=Path(ctx['root']);paths=list((root/'demand_checkout_records').glob('*.json'))
 paths += [root/name for name in ('kimchi_checkout_state_v1.json',)if(root/name).is_file()]
 aliases={ctx['name'],ctx['shop_url']};hashes={}
 def walk(v):
  if isinstance(v,dict):
   token=v.get('jwt')or v.get('checkout_jwt')
   if isinstance(token,str):
    q=ss.mk.jwt_payload(token,ctx['wallet'])
    if isinstance(q,dict)and isinstance(q.get('shop_url'),str):aliases.add(q['shop_url'])
   for x in v.values():walk(x)
  elif isinstance(v,list):
   for x in v:walk(x)
 for path in sorted(set(paths)):
  hashes[str(path.relative_to(root))]=sha(path);walk(load(path))
 return sorted(aliases),hashes

def ledger_ok(ledger):
 require(ledger.get('state')=='ok'and ledger.get('complete')is True and not any(ledger.get(k)for k in ('error','gaps','link_breaks','conflicts')),'ledger_incomplete')
 rows=ledger.get('rows');require(isinstance(rows,list)and bool(rows),'ledger_empty')
 require([r.get('seq')for r in rows]==list(range(1,len(rows)+1))and ledger.get('cursor')==len(rows),'ledger_origin_or_gap')
 require(all(rows[i].get('prev')==rows[i-1].get('hash')for i in range(1,len(rows))),'ledger_link_break')

def costs(inv,price):
 facts=ss.cost_check(inv,price,ss.UNIT)
 exact=sum((Decimal(str(facts[k]))for k in ('acquisition_paid_plus_gas','due_upper','future_storage_upper')),Decimal(0))
 return facts,exact,math.ceil(exact)

WORKER=HERE/'native_stage_worker.py';WORKER_TIMEOUT=ps.CHILD_TIMEOUT+30;WORKER_MAX_OUT=4<<20
SCRATCH='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch'
def stage_worker(mode,stage,request):
 # Fresh process: unchanged Root modules, unpatched by the in-actor HOLD; no ctx/token/key passed, only stage path + aliases.
 import os,subprocess
 allowed={'SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','PATHEXT','PATH','LANG','LC_ALL','TZ'}
 env={k:v for k,v in os.environ.items()if k.upper()in allowed}
 env.update(TMP=SCRATCH,TEMP=SCRATCH,TMPDIR=SCRATCH)
 try:p=subprocess.run([sys.executable,'-I','-X','utf8',str(WORKER),mode,str(Path(stage).resolve())],input=json.dumps(request).encode(),
   capture_output=True,timeout=WORKER_TIMEOUT,env=env,cwd=str(stage))
 except subprocess.TimeoutExpired:raise ValueError('native_stage_worker_timeout')
 require(p.returncode==0,'native_stage_worker_failed');require(len(p.stdout)<=WORKER_MAX_OUT,'native_stage_worker_output_too_large')
 try:out=json.loads(p.stdout)
 except ValueError:raise ValueError('native_stage_worker_output_invalid')
 require(isinstance(out,dict),'native_stage_worker_output_invalid');return out

def write_pointer(cfg,stage,ctx,extra):
 import native_offer_approval as n
 names=(*FILES,ps.BOUNDS,ps.PROPOSAL,reader.ACTIVATION,'authenticated_inventory_private.json','ledger_input_private.json','RESULT.json')
 manifest={'schema':SCHEMA,'stage_dir':str(Path(stage).resolve()),'context':ctx,'files':{name:sha(Path(stage)/name)for name in names},
           'code':code_hashes(),'cost_proofs':cost_proof(),**extra}
 ptr={'schema':SCHEMA,'body':manifest,'hmac':hmac.new(n._key(cfg),canon(manifest),hashlib.sha256).hexdigest()}
 cfg.pointer_path.parent.mkdir(parents=True,exist_ok=True);ps.atomic_write(str(cfg.pointer_path),ptr)
 return ptr

def prepare(cfg,ctx,inventory,ledger,now):
 import shutil
 unit_ok(inventory,ctx,now);ledger_ok(ledger);aliases,journals=own_aliases(ctx);cost_proof()
 stage=cfg.pointer_path.parent/'stages'/secrets.token_hex(16);stage.mkdir(parents=True)
 for name in FILES:
  target=stage/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,target)
 bounds=ps.load_bounds(ROOT);ceiling=bounds['skus'][ss.SKU]['ceiling_credits']
 facts,exact,upper=costs(inventory,ceiling)
 bounds['skus'][ss.SKU]['all_in_cost_credits']=ss.KNOWN_COST
 bounds['skus'][ss.SKU]['cost_upper_bound_credits']=upper
 ps.atomic_write(str(stage/ps.BOUNDS),bounds)
 inv={'ok':True,'raw':inventory,'raw_sha256':hashlib.sha256(canon(inventory)).hexdigest(),'fetched_at':now}
 ps.atomic_write(str(stage/'authenticated_inventory_private.json'),inv)
 ps.atomic_write(str(stage/'ledger_input_private.json'),ledger)
 proposal=stage_worker('propose',stage,{'now':int(math.floor(now)),'aliases':aliases}).get('proposal')
 require(isinstance(proposal,dict)and proposal==load(stage/ps.PROPOSAL),'native_stage_worker_proposal_mismatch')
 entry=proposal['prices'].get(ss.SKU);require(entry is not None,'native_rule_rejected')
 price=entry['price'];costs(inventory,price)
 activation={'schema':reader.SCHEMAS[0],'owner_message_id':'1575301022505508996','accepted':True,'generation_only':False,
             'reader_sha256':sha(ROOT/'price_reader.py'),**ps.closure_hashes(str(stage))}
 path=stage/reader.ACTIVATION;path.parent.mkdir(parents=True,exist_ok=True);ps.atomic_write(str(path),activation)
 mode,prices=reader.state(str(stage),now,{ss.UNIT:'C'});require(mode=='active'and prices.get(ss.SKU)==price,'original_consumer_rejected')
 result={'schema':SCHEMA,'native_price':price,'generated_at':proposal['generated_at'],'publication':False,
         'source_kind':'unchanged_native_rule_not_a_Model_reply','cost_upper_exact':str(exact),'cost_upper_integer':upper,
         'rounding':'ceil exact conservative storage-inclusive upper to whole credits; actual acquisition unchanged',
         'cost_facts':facts,'eligible_sequences':entry['firewall_passed_seqs'],'own_aliases':aliases,'journals':journals}
 ps.atomic_write(str(stage/'RESULT.json'),result)
 write_pointer(cfg,stage,ctx,{'own_aliases':aliases,'journals':journals})
 return stage,result

def verify(cfg,now,ctx,current_inventory):
 import native_offer_approval as n
 require(isinstance(ctx,dict)and set(ctx)=={'root','wallet','shop_url','name','market'},'actor_context_required')
 require(cfg.pointer_path.is_file(),'native_candidate_pointer_missing')
 ptr=load(cfg.pointer_path);m=ptr.get('body');require(ptr.get('schema')==SCHEMA and isinstance(m,dict),'signed_candidate_required')
 key=cfg.key_path.read_bytes();require(len(key)==32,'candidate_key_missing')
 require(hmac.compare_digest(hmac.new(key,canon(m),hashlib.sha256).hexdigest(),ptr.get('hmac','')),'candidate_mac')
 require(m.get('context')==ctx,'candidate_actor_context_mismatch')
 stage=Path(m['stage_dir']).resolve();base=(cfg.pointer_path.parent/'stages').resolve()
 require(base in stage.parents and not stage.is_symlink(),'stage_path_outside_private_root')
 require(m.get('code')==code_hashes(),'candidate_code_changed');require(m.get('cost_proofs')==cost_proof(),'candidate_cost_proof_changed')
 names=set((*FILES,ps.BOUNDS,ps.PROPOSAL,reader.ACTIVATION,'authenticated_inventory_private.json','ledger_input_private.json','RESULT.json'))
 require(set(m['files'])==names,'evidence_file_set')
 for name,digest in m['files'].items():require(sha(stage/name)==digest,'candidate_file_changed')
 for name in FILES:require(sha(stage/name)==sha(ROOT/name),'native_source_changed')
 result=load(stage/'RESULT.json');inv=load(stage/'authenticated_inventory_private.json');ledger=load(stage/'ledger_input_private.json')
 require(inv.get('ok')is True and not inv.get('error'),'inventory_capture_failed')
 bounds=load(stage/ps.BOUNDS);proposal=load(stage/ps.PROPOSAL)
 aliases,journals=own_aliases(ctx);require(m['own_aliases']==aliases and m['journals']==journals,'own_journal_aliases_changed')
 ledger_ok(ledger);unit_ok(inv['raw'],ctx,now);unit_ok(current_inventory,ctx,now)
 require(inv.get('raw_sha256')==hashlib.sha256(canon(inv['raw'])).hexdigest(),'inventory_snapshot_digest')
 generation=proposal.get('generated_at');require(type(generation)is int and generation<=now+60,'native_generation_time')
 expiry=generation+bounds['max_policy_age_seconds']
 require(type(inv.get('fetched_at'))in(int,float)and generation-120<=inv['fetched_at']<=generation+1,'inventory_capture_age')
 require(now<expiry,'native_candidate_stale')
 baseline=ps.load_bounds(ROOT);expected=copy.deepcopy(baseline)
 facts,exact,upper=costs(inv['raw'],baseline['skus'][ss.SKU]['ceiling_credits'])
 expected['skus'][ss.SKU]['all_in_cost_credits']=ss.KNOWN_COST;expected['skus'][ss.SKU]['cost_upper_bound_credits']=upper
 require(bounds==expected and result.get('cost_upper_exact')==str(exact)and result.get('cost_upper_integer')==upper,'cost_bounds_not_factual')
 replay=stage_worker('replay',stage,{'aliases':aliases});native,accepted=replay.get('native'),replay.get('accepted')
 require(isinstance(native,dict)and isinstance(accepted,dict),'native_replay_mismatch')
 require(native.get('state')=='ran'and native.get('native_output')==proposal.get('raw_native_output'),'native_replay_mismatch')
 require(proposal.get('prices')==accepted,'native_guard_metadata_mismatch')
 derived=accepted.get(ss.SKU);require(derived is not None,'native_guard_rejected')
 require(result.get('eligible_sequences')==derived['firewall_passed_seqs'],'eligible_sequences_mismatch')
 price=result.get('native_price');require(type(price)is int and price>0,'native_price_absent')
 require(proposal.get('prices',{}).get(ss.SKU,{}).get('price')==price==native['native_output']['prices'][ss.SKU]['price'],'native_price_binding')
 mode,prices=reader.state(str(stage),now,{ss.UNIT:'C'});require(mode=='active'and prices.get(ss.SKU)==price,'original_reader_did_not_consume_native_p')
 current=ss.cost_check(current_inventory,price,ss.UNIT)
 independent_cost_parts={k:v for k,v in facts.items()if k not in('shop_fee','net')}
 selected=set(derived['firewall_passed_seqs'])
 eligible=[{'seq':r['seq'],'ts':r.get('ts'),'round':r.get('round'),'kind':r.get('kind'),
   'data':{k:v for k,v in r.get('data',{}).items()if k in('sku','grade','claim','price','amount','shop','buyer','warranty_hours','remaining_hours','remaining_life_hours','unit','order')}}
   for r in ledger['rows']if r['seq']in selected]
 return {'stage':str(stage),'pointer':m,'pointer_sha256':sha(cfg.pointer_path),'result_sha256':sha(stage/'RESULT.json'),
   'native_price':price,'native_basis':derived['basis_label'],'cost_upper_exact':str(exact),
   'cost_parts_exact':independent_cost_parts,'current_economics':dict(current,evaluated_price_credits=price),
   'eligible_settlements':eligible,'ledger_coverage':{'first_sequence':ledger['rows'][0]['seq'],'last_sequence':ledger['cursor'],'complete':True,'hash_linked_not_independently_authenticated':True},
   'cost_upper_integral_ceiling':upper,'ttl_expires_at':min(expiry,now+600),
   'ttl_cap_seconds':bounds['max_policy_age_seconds'],'eligible_sequences':derived['firewall_passed_seqs'],
   'current_cost_check':current,'evidence_manifest_sha256':hashlib.sha256(canon(m)).hexdigest()}
