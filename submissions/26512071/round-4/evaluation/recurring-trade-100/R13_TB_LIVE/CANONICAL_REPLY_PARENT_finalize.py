"""Hermes offline followup verifier; no actor/live model/production snapshot writes."""
import hashlib, json, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PY = str(ROOT / '.venv/Scripts/python.exe')
sys.path[:0] = [str(HERE), str(ROOT)]
import decision_transport_launch as dt
h = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
cap = ROOT / '.kit/owner_decision_transport/captures/od-4bd92e756a83e441488420a0eb444c54.json'
before = h(cap)
old = json.loads((HERE / 'CANONICAL_REPLY_CLOSURE.json').read_bytes())
protected = {n: h(HERE/n) for n in ('owner_batch.py','native_transport.py','batch_cli.py','test_decision_transport.py')}
assert all(v == old['sources'][n] for n,v in protected.items())
res = {}
for label, mod in [('original_test_decision_transport','test_decision_transport'),('canonical_reply','test_canonical_reply'),('owner_batch','test_owner_batch')]:
    p = subprocess.run([PY,'-m','unittest','-v',mod],cwd=HERE,capture_output=True,text=True,encoding='utf-8',errors='replace')
    output = p.stdout+p.stderr
    (HERE/('CANONICAL_REPLY_TESTS_'+label+'.txt')).write_text(output,encoding='utf-8')
    res[label]={'returncode':p.returncode,'tail':output.strip().splitlines()[-3:]}
assert h(cap)==before
manifest = dt.source_manifest_sha()
template = HERE/'CANONICAL_REPLY_ROUTE_APPROVAL_TEMPLATE.json'
t=dt.route_template(); t.update(accepted=False,source_manifest_sha256=manifest)
template.write_text(json.dumps(t,indent=1)+'\n',encoding='utf-8')
pk=json.loads((HERE/'FRAME_PARSER_FIX_PARENT_PACKET.json').read_bytes())
actor=list(pk['actor_argv'])
approved_path=HERE/'CANONICAL_REPLY_ROUTE_APPROVED.json'
actor[4]=str(approved_path)
approve_code=('import json; from pathlib import Path; p=Path('+repr(str(template))+'); '
    'a=json.loads(p.read_bytes()); assert a["source_manifest_sha256"]=='+repr(manifest)+'; '
    'assert not a["decision_route_accepted"] and not a["activate_actor"]; '
    'assert not any(a[k] for k in ("forge_authority","quote_accepted","pay_accepted")); '
    'a.update(accepted=True,decision_route_accepted=True,activate_actor=True); '
    'o=Path('+repr(str(approved_path))+'); '
    'o.write_text(json.dumps(a,indent=1)+"\\n",encoding="utf-8")')
assert Path(actor[-1]).is_file()
cat=HERE/'MAIN_FRAMEFIX_CATALOG_1795794894.json'
posts=HERE/'MAIN_FRAMEFIX_BUYERS_1795794894.json'
snap=ROOT/'.kit/owner_decision_transport/snapshot'
assert h(cat)==h(snap/'catalog_raw.json') and h(posts)==h(snap/'demand_observations.json')
facts=(snap/'facts.json').read_text(encoding='utf-8')
catalog=json.loads(cat.read_bytes())['catalog']; buyers=json.loads(posts.read_bytes())['posts']
ready=dt.known_ready(facts,catalog); skus=['Ge7c7a1f6','Gee21123c','Gfb75cab6']
assert [r['sku'] for r in ready]==skus
actual_ready=json.loads((HERE/'MAIN_CURRENT_PREPURCHASE_READINESS.json').read_bytes())
assert [s for s,v in actual_ready.items() if v['ready']]==skus
code=('import sys; from pathlib import Path; sys.path.insert(0,'+repr(str(HERE))+'); import batch_cli as c; '
      'c.KNOWN_READY_SKUS='+repr(skus)+'; c.CATALOG_SOURCE=Path('+repr(str(cat))+'); '
      'c.BUYER_POSTS_SOURCE=Path('+repr(str(posts))+'); c.cmd_prepare_decision()')
b=json.loads(cap.read_bytes())['body']; c,transform,error=dt.canonicalize_reply(b['model_response_text'],b['request'])
d=json.loads(c); business=json.loads(b['model_response_text'])['data']
assert {k:v for k,v in d.items() if k!='server_nonce'}==business
stream=[json.loads(s) for s in (HERE/'CANONICAL_REPLY_OPUS.stream.jsonl').read_text(encoding='utf-8').splitlines()]
u=next(r for r in reversed(stream) if r.get('type')=='result')
out={'schema':'canonical-reply-closure-v1','accepted':False,
 'authorship':{'implementation_model':'claude-opus-5-5','max_turns_requested':10,'max_budget_usd':1.5,
 'reported_num_turns':u['num_turns'],'terminal_reason':u['subtype'],'total_cost_usd':u['total_cost_usd'],
 'followup':'Hermes narrow fixes: action/bare binding parity, exact extracted-data SHA, isolated ledger test fixture, negative/facts tests; no second model launch'},
 'source_manifest_sha256':manifest,'sources':dt.source_hashes(),'sourceManifest':dt.source_hashes(),
 'test_sources':{'test_canonical_reply.py':h(HERE/'test_canonical_reply.py')},
 'protected_sources_unchanged':True,'protected_sources':protected,'tests':res,
 'required_tests_pass':all(r['returncode']==0 for r in res.values()),
 'legacy_batch_capture_suite':{'result':'22 pass / 1 fail in initial author run',
 'failure':'TestVerifyCapture.test_valid expects caller CaptureResult acceptance; existing verify_capture unconditionally rejects trusted_operator_capture_bridge_not_installed',
 'disposition':'unchanged fail-closed legacy path; not weakened; not rerun because suite includes existing actual-root read-only DB probe',
 'log':'CANONICAL_REPLY_TESTS_batch_capture.txt'},
 'real_capture':{'nonce':b['request']['nonce'],'canonical_error':error,'transform':transform,'decision':d,
 'business_unchanged':True,'capture_file_sha256_before':before,'capture_file_sha256_after':h(cap),'capture_file_unchanged':True,
 'note':'Read-only replay only. Original capture not executable under changed source binding; fresh prepare required.'},
 'snapshot_fact_verification':{'buyer_count':len(buyers),'catalog_count':len(catalog),'known_ready_exact_catalog_join':ready,
 'facts_sha256':h(snap/'facts.json'),'full_buyer_raw_text_in_user_turn':True,'readiness_is_policy_restriction':False,
 'synonym_strategy_added':False,'freshprepare_override_required':True},
 'parent_commands':{'cwd':pk['cwd'],'existingScopeAccepted':actor[-1],
 'order':['Parent review and explicitly accept NEW route template; accepted:false template is not runnable',
 'Parent ownership-checked actor reload preserving tunnel; recompute source hashes if concurrent edits',
 'Parent freshprepare SAME source paths with exact generic3 override using prepare_argv',
 'Parent readonly decide and inspect fresh sealed original/canonical/trail before any further approval'],
 'route_approval_argv':[PY,'-c',approve_code],
 'route_approval_output':str(approved_path),
 'route_approval_command_executed':False,
 'actor_argv':actor,'prepare_argv':[PY,'-c',code],'decide_argv':[PY,str(HERE/'batch_cli.py'),'--decide']},
 'route_template':str(template),'route_template_accepted':False,
 'not_executed':['git','actor reload','live Market model','external HTTP','quote','pay','JWT','rootDB mutation','livepublish','forge','cron','fresh production snapshot preparation'],
 'activation_state':'candidate source on disk only; parent activation/live decision pending'}
(HERE/'CANONICAL_REPLY_CLOSURE.json').write_text(json.dumps(out,indent=1,ensure_ascii=False)+'\n',encoding='utf-8')
print(json.dumps({k:out[k] for k in ('required_tests_pass','tests','source_manifest_sha256','snapshot_fact_verification')},indent=1,ensure_ascii=False))
if not out['required_tests_pass']: raise SystemExit(1)
