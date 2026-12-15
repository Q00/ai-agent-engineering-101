"""Offline parent verification/receipt only. No runtime or live state changes."""
import hashlib, json, subprocess, sys
from pathlib import Path
import decision_transport_launch as dt
H = Path(__file__).resolve().parent
receipt_path = H / 'FRAME_PARSER_FIX_RECEIPT.json'
r = json.loads(receipt_path.read_bytes())
py = dt.ROOT / '.venv/Scripts/python.exe'
cmd = [str(py), '-m', 'unittest', '-v', 'test_decision_transport']
p = subprocess.run(cmd, cwd=H, capture_output=True, text=True, encoding='utf-8', errors='replace')
(H/'FRAME_PARSER_FIX_TEST_OUTPUT.txt').write_text(p.stdout+p.stderr, encoding='utf-8')
sources = dt.source_hashes()
manifest_sha = dt.source_manifest_sha()
cap_hashes = {n:dt.sha256((dt.CAPTURES/n).read_bytes()) for n in r['captures_sha256_before']}
r.update(test_command=cmd, test_cwd=str(H), python=str(py), returncode=p.returncode,
         tests_ran=next((x for x in p.stderr.splitlines() if x.startswith('Ran ')), None),
         result_tail=p.stderr.strip().splitlines()[-3:],
         source_sha256_after={n:sources[n] for n in ('decision_transport_launch.py','test_decision_transport.py')},
         source_manifest_sha256=manifest_sha, captures_sha256_after=cap_hashes,
         captures_unchanged=cap_hashes==r['captures_sha256_before'],
         author_execution={'model':'claude-opus-5-5','session_id':'a82a9d45-5fd1-48c2-a43c-fc50ed0f8f73',
                           'initial_max_turns':10,'correction_max_turns':2,
                           'turn_limit_exception':'initial source patch artifacts required Hermes application; correction used 2 additional turns; disclosed, not claimed 10-turn compliant',
                           'reported_cumulative_cost_usd':1.04806,
                           'source_authorship':'Opus patch artifact applied by Hermes; correction source edits by Opus'},
         initial_issue='default Python lacked eth_account; actual repository .venv used for final tests',
         optional_stage1_readiness='deferred per user allowance; see FRAME_PARSER_FIX_HANDOFF.ko.md',
         live_http_model_db_actions='No live model/HTTP/DB writes; offline models mocked and DBs temporary')
receipt_path.write_text(json.dumps(r,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
(H/'FRAME_PARSER_FIX_SOURCE_MANIFEST.json').write_text(json.dumps({'sources':sources,'source_manifest_sha256':manifest_sha,'parent_recalculate_required':True},indent=2)+'\n',encoding='utf-8')
a=dt.route_template(); a['source_manifest_sha256']=manifest_sha
approval=H/'FRAME_PARSER_FIX_ROUTE_APPROVAL_TEMPLATE.json'
approval.write_text(json.dumps(a,indent=2)+'\n',encoding='utf-8')
argv=[str(py),str(H/'decision_transport_launch.py'),'--run','--route-approved',str(approval),str(dt.MAIN_LAUNCH.parent/'PARENT_ACCEPTED.json')]
packet={'schema':'frame-parser-fix-parent-packet-v1','accepted':False,'source_manifest_sha256':manifest_sha,
        'cwd':str(dt.ROOT),'actor_argv':argv,'argv_is_unexecutable_until_parent_accepts_route_and_activation':True,
        'parent_order':['wait for parallel checkout child; recalculate complete source manifest and approvals',
                        'review and explicitly accept separate route template/actor activation only; quote/pay/forge remain false',
                        'ownership-check exact old actor and preserve tunnel; actor reload with actor_argv after approval',
                        'fresh prepare using batch_cli --prepare-decision; old snapshot/capture source binding invalid after source change',
                        'batch_cli --decide (readonly decision only); inspect decision_available/query_error and sealed capture',
                        'no execute/quote/pay under this packet'],
        'source_implementation':'complete args subdocument decoded with JSONDecoder.raw_decode; no missing brace appended; no value or identifier repair'}
(H/'FRAME_PARSER_FIX_PARENT_PACKET.json').write_text(json.dumps(packet,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print(json.dumps({'returncode':p.returncode,'tests':r['tests_ran'],'captures_unchanged':r['captures_unchanged'],'manifest_sha256':manifest_sha,'source_sha256':r['source_sha256_after']},indent=2))
if p.returncode or not r['captures_unchanged']: sys.exit(1)
