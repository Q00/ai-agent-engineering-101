from pathlib import Path
import os, json, time, subprocess, hashlib
import psutil
R=Path.cwd().resolve();D=R/'evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565';H=D/'SALE_NATIVE_OPUS_20261201'
O=D/'BOOTSTRAP_SEAM_20261201_0318';O.mkdir(exist_ok=True)
exe=Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
brief=f'''You are the exact requested Claude Opus 5.5 implementation author. One narrowly bounded SOURCE-ONLY task; no fallback, max20 turns/$3. Root {R}. Read {D/'CONTINUOUS_OPERATIONS.md'} and saved verification {D/'SUPERVISOR_VERIFICATION_20261130T181554890414Z/receipt.json'}.
Parent independently reran all10 sale suites; all passed on STABLE candidate bytes. Real installer+HTTP+official forge_runner+ephemeral SDK JWT positive and HOLD-row/missingDB/alias negatives now pass. Do not repeat or redesign those repairs.
Actual remaining reproduced blocker is {H/'sale_service.py'} lines686-689: production CLI deliberately refuses production_serve_requires_parent_hold_launch_composition. Existing actor is PARENT_HOLD_LAUNCH PID9444/birth1796059190.9662127, root hold_maintenance unchanged. We need a testable minimal parent-callable bootstrap seam, NOT a new full-service architecture.
Exclusive output ownership: write ONLY under {O}, specifically bootstrap_candidate.py, test_bootstrap_candidate.py, RESULT.json/RESULT.md and logs. Existing sale_service.py/candidate_hold_maintenance.py/source owners may be concurrent; do NOT edit them, live root files, tools, config, keys, financial DB, schedules, approvals, state or shared sources. Read sources as needed but never read credential files or environment secret values. No git, joins, provider calls, network, live services, payment, live signatures, activation or restart. Do not use Agent/Task/subagents.
Implement an explicit opt-in callable adapter which composes existing corrected candidate HMC + SaleRuntime at the REAL existing parent's install-hook/SDK cmd_run seam. Preserve loaded instance guard identities and default HOLD; do not globally unwrap signer. Parent explicitly supplies accepted activation/key/context; candidate must not generate authority or copy keys. Require rejection on missing activation/price/source/root/URL validation BEFORE creating live capabilities. Reuse existing validators and preserve official Mind/Toolbox/SDK. Keep the callable SOURCE-ONLY uninstalled. Prove with capability-free doubles plus existing ephemeral fixture as feasible that exact parent bootstrap order installs HOLD then runtime then original main/cmd_run and that missing/invalid dependencies remain HOLD. No actual CLI live/start calls. Use project {R/'.venv/Scripts/python.exe'} and scoped clean environment. Sources must be hashed before/after; stop if concurrent input mutation. Keep synthetic fixture evidence explicit. If broader gaps prevent a safe adapter, return concrete minimal blocker rather than scaffold success. State exactly which acceptance is implemented versus NOT_TESTED. Save exact RESULT and actual test outputs. No production readiness claims. Finish within bounded run.'''
(O/'BRIEF.txt').write_text(brief,encoding='utf8')
lock=D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock';owner={'owner_id':O.name,'pid':os.getpid(),'birth':psutil.Process().create_time()}
fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,json.dumps(owner).encode());os.close(fd)
try:
 for p in psutil.process_iter(['pid','name']):
  try:
   if (p.info['name'] or '').lower()=='claude.exe' and str(R).lower() in p.cwd().lower():raise RuntimeError('task-owned native author already alive')
  except psutil.Error:pass
 cmd=[str(exe),'-p','Read full bounded task on stdin.','--model','claude-opus-5-5','--max-turns','20','--max-budget-usd','3','--output-format','stream-json','--verbose','--permission-mode','bypassPermissions','--allowedTools','Read,Edit,Write,Bash,Glob,Grep','--disallowedTools','Agent,Task']
 env=dict(os.environ);env.pop('PYTHONPATH',None);env['PYTHONIOENCODING']='utf-8';env['PYTHONNOUSERSITE']='1'
 out=(O/'author.stream.jsonl').open('w',encoding='utf8');err=(O/'author.stderr.txt').open('w',encoding='utf8')
 p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=out,stderr=err,text=True,encoding='utf8',cwd=R,env=env)
 launch={'pid':p.pid,'birth':psutil.Process(p.pid).create_time(),'cwd':str(R),'model_requested':'claude-opus-5-5','result_path':str(O/'RESULT.json'),'started':time.time(),'scope':'candidate bootstrap seam only; no live activation'}
 (O/'LAUNCH.json').write_text(json.dumps(launch,indent=2),encoding='utf8')
 sp=D/'CONTINUOUS_SUPERVISOR_STATE.json';s=json.loads(sp.read_text(encoding='utf8'));s.update(phase='BOOTSTRAP_SEAM_AUTHOR_ACTIVE',authors=[launch],next_action='On verified native exit consume exact bootstrap seam RESULT and independent tests; no production start until parent acceptance; keep UNKNOWN halt.')
 s['receipt_paths'].append(str(O/'LAUNCH.json'));sp.write_text(json.dumps(s,indent=2),encoding='utf8')
 p.stdin.write(brief);p.stdin.close()
finally:
 if json.loads(lock.read_text())==owner:lock.unlink()
try:rc=p.wait(timeout=1500)
except subprocess.TimeoutExpired:
 p.terminate();rc=p.wait(timeout=30)
finally:out.close();err.close()
(O/'EXIT.json').write_text(json.dumps({'exit_code':rc,'finished':time.time(),'launch':launch},indent=2),encoding='utf8')
print(json.dumps({'exit_code':rc,'receipt':str(O/'EXIT.json')}))
