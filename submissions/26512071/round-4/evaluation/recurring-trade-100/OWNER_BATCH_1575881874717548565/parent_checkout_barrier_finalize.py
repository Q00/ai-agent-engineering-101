"""Freeze final independent evidence and executable parent commands, without live state changes."""
import hashlib,json,pathlib,re,subprocess,sys
HERE=pathlib.Path(__file__).resolve().parent
p=subprocess.run([sys.executable,'-B','-m','unittest','test_checkout_closure','test_checkout_bridge','test_owner_batch','test_checkout_barrier','test_parent_checkout_barrier','-v'],cwd=HERE,capture_output=True,text=True)
log=p.stdout+'\n'+p.stderr
(HERE/'CHECKOUT_BARRIER_HERMES_TESTS.txt').write_text(log,encoding='utf-8')
assert p.returncode==0,log[-4000:]
n=int(re.search(r'Ran (\d+) tests',log).group(1));ids=re.findall(r'^(test_\S+) \(([^)]+)\) \.\.\.',log,re.M)
copy_proc=subprocess.run([sys.executable,'-B','parent_checkout_barrier_copy_verify.py'],cwd=HERE,capture_output=True,text=True)
assert copy_proc.returncode==0,copy_proc.stdout+copy_proc.stderr
old=json.loads((HERE/'CHECKOUT_BARRIER_CLOSURE.json').read_text(encoding='utf-8'))
if not (HERE/'CHECKOUT_BARRIER_OPUS_REPORTED_CLOSURE.json').exists():
    (HERE/'CHECKOUT_BARRIER_OPUS_REPORTED_CLOSURE.json').write_text(json.dumps(old,indent=2,ensure_ascii=False),encoding='utf-8')
stream=[json.loads(l) for l in (HERE/'CHECKOUT_BARRIER_AUTHOR_STREAM.jsonl').read_text(encoding='utf-8').splitlines()]
result=next(x for x in reversed(stream) if x.get('type')=='result')
models=sorted({x.get('message',{}).get('model') for x in stream if x.get('type')=='assistant' and x.get('message',{}).get('model')})
proof=json.loads((HERE/'CHECKOUT_BARRIER_PARENT_COPY_PROOF.json').read_text(encoding='utf-8'))
files=['checkout_closure.py','checkout_barrier.py','checkout_bridge.py','test_checkout_closure.py','test_checkout_barrier.py','test_parent_checkout_barrier.py']
sha={x:hashlib.sha256((HERE/x).read_bytes()).hexdigest() for x in files}
py='../../../.venv/Scripts/python.exe -B'; root='C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4'
cli={'cwd':str(HERE),'template_before_stop':f'{py} checkout_barrier.py approval-template --root "{root}" --db "{root}/.kit/recurring_trade_100_v1.sqlite3" --generation-record "{root}/evaluation/forum-engagement-claude/generation.json"',
'current_unapproved_template':'CHECKOUT_BARRIER_PARENT_APPROVAL_TEMPLATE.json',
'after_parent_stop_readonly_proof':f'{py} checkout_barrier.py proof --approval CHECKOUT_BARRIER_PARENT_APPROVED.json',
'confirmed_receipt_only_apply':f'{py} checkout_barrier.py apply --approval CHECKOUT_BARRIER_PARENT_APPROVED.json --sku <APPROVED_SKU> --inventory <FRESH_FULL_INVENTORY_JSON> --market-address <VERIFIED_MARKET_ADDRESS>',
'recover_before_restart':f'{py} checkout_barrier.py recover --approval CHECKOUT_BARRIER_PARENT_APPROVED.json',
'maintenance_state_gate':f'{py} checkout_barrier.py reader-gate --approval CHECKOUT_BARRIER_PARENT_APPROVED.json',
'disk_hash_check_not_reader_proof':f'{py} checkout_barrier.py verify-generation --root "{root}" --expect <APPLY_GENERATION_ID> --files <ALL_COMMITTED_RELATIVE_FILES_COMMA_SEPARATED>',
'prebuy_metadata_only':f'{py} checkout_barrier.py presale-dryrun --sku <CANDIDATE_SKU> --db "{root}/.kit/recurring_trade_100_v1.sqlite3"',
'full_verification':f'{py} -m unittest test_checkout_closure test_checkout_bridge test_owner_batch test_checkout_barrier test_parent_checkout_barrier -v'}
old.update(status='OFFLINE_UNITSET_AND_PARENT_BARRIER_CLOSED__LIVE_NOT_APPROVED',source_sha256=sha,parentCLI=cli,
 accepted=False,offline_acceptance=True,parent_independent_verification={'exit_code':p.returncode,'ran':n,'unique_test_ids':len(set(ids)),'log':'CHECKOUT_BARRIER_HERMES_TESTS.txt','copy_proof':'CHECKOUT_BARRIER_PARENT_COPY_PROOF.json','same_db_readonly_copy':True,'protected_current_copy_matches':13,'historical_baseline_drift':list(proof['historical_baseline_drift'])},
 author_process={'requested_model':'claude-opus-5-5','observed_assistant_models':models,'requested_max_turns':20,'sdk_num_turns':result.get('num_turns'),'requested_max_budget_usd':3,'actual_cost_usd':result.get('total_cost_usd'),'subtype':result.get('subtype'),'session_id':result.get('session_id'),'extra_author_calls':0,'note':'Author reached error_max_turns; saved implementation independently tested. Hermes added source-bound admission/recovery hardening, separately attributed below.'},
 parent_hardening=['Every reader_gate/recover/apply rechecks barrier, action and exact DB path/content; cross-action/cross-DB refused.',
 'Read-only installed-Hermes-python psutil census includes cwd and native workers; unknown cwd and actor ancestors fail closed. No package installed.',
 'Authoritative generation path pinned to evaluation/forum-engagement-claude/generation.json; recorded birth preserved with precise observed birth and recorded 0.0001sec resolution.',
 'Path escape checked before staging; complete old-or-new preimages checked before any replacement; unexpected original signed journal preserved.',
 'New-SKU metadata plan has null cost/unit and purchase_allowed:false regardless of inner readiness.',
 'On-disk generation check refuses incomplete transaction/empty file set and explicitly does NOT claim actual restarted readers verified.'],
 protected_note='13 current Root files byte-match same-DB Root copy. Original baseline retained: batch_capture.py and decision_transport_launch.py changed concurrently outside this author scope; no historical all13-unchanged claim, no restoration/overwrite attempted.',
 evidence_fixture={'ran':n,'result':'OK','log':'CHECKOUT_BARRIER_HERMES_TESTS.txt','original_suite':76,'note':'Total includes inherited/reloaded tests; unique count recorded separately.'},
 live={'executed':False,'root_mutation':False,'actor_stop_start':False,'live_census_readonly':True,'observed_actor_pid':[x['pid'] for x in proof['root_active_actor_observed']],'barrier_blocked_while_actor_alive':bool(proof['barrier_blocking']),'network':False,'pay_quote_livejwt_forge_cron':False},
 readiness={'generic3_same_db_rootcopy_ready':all(x['ready'] for x in proof['generic3_readiness'].values()),'newsku_purchase_allowed':False,'newsku_sale_or_deploy_ready':False,'risk_hold_approval_received':False,'same_db_has_batch_tables':bool(proof['same_db_provenance']['batch_table_counts']),'no_current_unit_or_cost_fabricated':True},
 residual_fullsale_steps=['Parent captures current approved source/DB/generation and exact owned tuple before stop; source drift invalidates old templates.',
 'Parent alone obtains maintenance responsibility approval, disables every restart source, stops exact actor/all Root workers/Signer18940. Oneoff must be never-started or completed with exact receipt and writer_count0. Root census must observe absence; no apply while active.',
 'Before any new-SKU purchase, complete official metadata/producer/checkout permission connection and actual sandbox positive acceptance, then obtain separate holding-risk/purchase approval. No such approval exists here.',
 'For already confirmed authorized receipts only, execute approved apply or recover under maintenance; verify every committed hash before restart.',
 'Parent restarts outside this module, obtains actual reader/issuer same-generation evidence (disk check alone is not sufficient), and only then separately authorizes public Root activation. No automatic accepted:true flip and live owner-oneoff remains refused.'])
old['approval_required_fields']+=['owned_actor cmdline/cwd + birth_observed','oneoff_status not_started OR completed+completion receipt hash+writer_count0']
(HERE/'CHECKOUT_BARRIER_CLOSURE.json').write_text(json.dumps(old,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({'status':old['status'],'tests':n,'unique':len(set(ids)),'protected_current_copy_matches':13,'baseline_drift':list(proof['historical_baseline_drift']),'source_sha256':sha,'author_cost':result.get('total_cost_usd'),'author_subtype':result.get('subtype')},indent=2))
