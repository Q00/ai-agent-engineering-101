import pathlib,subprocess,json,hashlib,os,decimal
H=pathlib.Path(__file__).resolve().parent;R=H.parents[3];P=str(R/'.venv/Scripts/python.exe')
env=dict(os.environ,PYTHONIOENCODING='utf-8');env['PATH']=str(R/'.venv/Scripts')+os.pathsep+env.get('PATH','')
checks=[]
for name,args,cwd in [('regression',['-m','unittest','test_sale_native','test_boundary_toolbox','test_boundary_ownership','test_service_composition','test_hermes_correction'],H),('start_hold',[str(H/'sale_service.py'),'start','--state-dir',str(H/'parent_cli_probe')],R),('status',[str(H/'sale_service.py'),'status','--state-dir',str(H/'parent_cli_probe')],R)]:
 p=subprocess.run([P]+args,cwd=cwd,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)
 (H/f'SERVICE_PARENT_{name}.stdout.txt').write_text(p.stdout,encoding='utf-8');(H/f'SERVICE_PARENT_{name}.stderr.txt').write_text(p.stderr,encoding='utf-8');checks.append({'name':name,'argv':[P]+args,'cwd':str(cwd),'exit_code':p.returncode});print(name,p.returncode,p.stderr[-150:])
stream=[json.loads(l) for l in (H/'SERVICE_AUTHOR_STREAM.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()];ids=[];first=None
for e in stream:
 m=e.get('message',{});mid=m.get('id')
 if e.get('type')=='assistant' and mid and mid not in ids:ids.append(mid)
 for b in m.get('content',[]):
  if isinstance(b,dict) and b.get('type')=='tool_use' and b.get('name')=='Write' and first is None:first=len(ids)
rec={'overall':'PARTIAL_OFFLINE_SEAM_VERIFIED_NOT_READY_FOR_PRODUCTION','deployed':False,'live_calls':0,'model':'claude-opus-5-5','configured_turn_cap':30,'configured_usd_cap':3,'observed_assistant_message_ids':len(ids),'first_source_write_assistant_message':first,'author_terminal_timeout_seconds':420,'author_exit_code':None,'author_total_cost_usd':None,'author_final_event':False,'no_additional_call_or_fallback':True,'parent_checks':checks,'fresh_price_provider_complete':False,'start_cli_starts_service':False,'post_sign_inventory_recheck':False,'buyer_authenticated_or_jwt_bound':False,'sdk_install_full_bootstrap_tested':False,'cost_blocked':True,'old_due_is_not_current':True,'fixture9692_net_after_known_cost_shopfee_and_historical5238':str(decimal.Decimal(9692)-decimal.Decimal(306)-decimal.Decimal('8757.175')-decimal.Decimal(5238)),'operational_missing':['Parent activation provenance/source hash/owner grant validation (opened_by=parent string alone is not authority)','Actual production launcher/bootstrap and CLI service start; current start only installs activation','Executable parent fresh official price artifact provider and consumer integration; historical fixture only','Authenticated buyer binding, not merely claimed_from in a server record','Fresh post-sign/pre-delivery inventory+storage bound verification','Cross-process duplicate-order exclusion; current runtime uses threading lock only','Cost due contract and conservative short-time delivery upper bound; intentionally blocked']}
(H/'SERVICE_IMPLEMENT_RESULT.json').write_text(json.dumps(rec,indent=2,ensure_ascii=False),encoding='utf-8')
files=[p for p in H.glob('SERVICE*') if p.is_file() and p.name!='SERVICE_SOURCE_MANIFEST.json']+[H/n for n in ['sale_service.py','test_sale_service.py','run_service_author.py','verify_service_parent.py','finalize_service_parent.py']]
manifest={str(p.relative_to(H)):{'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size} for p in files}
(H/'SERVICE_SOURCE_MANIFEST.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8');print(json.dumps(rec,ensure_ascii=False))
