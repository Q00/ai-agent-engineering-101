"""One bounded source-only Opus continuation; no market/financial capabilities."""
import datetime, hashlib, json, os, pathlib, subprocess, time
import psutil
D = pathlib.Path(__file__).resolve().parent
R = D.parents[2]
W = D/'SALE_NATIVE_OPUS_20261201'
O = W/'production_composition_20261201T0240'
O.mkdir(exist_ok=False)
owner = {'owner_id': O.name, 'pid': os.getpid(), 'birth': psutil.Process().create_time()}
lock = D/'CONTINUOUS_SUPERVISOR_TRANSITION.lock'
def write(p, obj):
    tmp = p.with_name(p.name+'.tmp')
    with tmp.open('x', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,p)
fd = os.open(lock, os.O_CREAT|os.O_EXCL|os.O_WRONLY)
p = None
try:
    with os.fdopen(fd,'w',encoding='utf-8') as f:
        json.dump(owner,f); f.flush(); os.fsync(f.fileno())
    for proc in psutil.process_iter():
        try:
            if proc.name().lower() in ('claude.exe','node.exe') and pathlib.Path(proc.cwd()).resolve()==R and 'claude-opus-5-5' in proc.cmdline():
                raise RuntimeError('existing_project_author_no_duplicate')
        except (psutil.AccessDenied,psutil.NoSuchProcess): pass
    old = json.loads((W/'completion_receipts/EXIT.json').read_text(encoding='utf-8'))
    assert old['exit_code']==0 and old['actual_model']=='claude-opus-5-5'
    tests = D/'SUPERVISOR_COMPLETION_TEST_20261130T173801Z/receipt.json'
    assert json.loads(tests.read_text())['exit_code']==0
    frozen = {str(f.relative_to(W)):hashlib.sha256(f.read_bytes()).hexdigest() for f in W.glob('*.py')}
    write(O/'PREIMAGE.json',frozen)
    prompt = '''Implement ONE narrowly bounded next slice of the MODIFIED, independently tested existing sale candidate: production composition seam. Exact claude-opus-5-5, max20 turns/$3 one call, no fallback/other models/subagents/git. Parent has independently rerun current 34 tests PASS (receipt SUPERVISOR_COMPLETION_TEST_20261130T173801Z). Previous author completed 26 turns at $2.4795786, not failed. This is NOT another full rewrite, price archaeology or repeated search.
Root C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4. Writable ONLY evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201. Save your new receipt/report under production_composition_20261201T0240. Interpreter Root/.venv/Scripts/python.exe; root on PYTHONPATH, venv Scripts on PATH. Read SERVICE_PARENT_CONTRACT_CORRECTIONS.md, completion_receipts/COMPLETION_20261201_REPORT.ko.md and actual sale_service.py first. Read root PARENT_HOLD_LAUNCH.py and decision_transport_launch.py only as needed. Do not run live launchers or any actual network/model/quote/pay/sign/join/wallet loads. No reading keys/tokens. Ephemeral fixture wallet + FakeRPC ONLY.
Concrete saved blocker sale_service.py lines639-642: production start unconditionally HOLD production_serve_requires_parent_hold_launch_composition, while serve_fixture works. Build a callable injection/composition adapter within owned candidate directory that the parent can invoke from its existing HOLD bootstrap, retaining official SDK/app/toolbox/model, exact initialized ctx and customer AI handling. Do NOT edit root files, live actor/tunnel/cron, SDK, price producer/reader, certificates/native tools, source approvals or financial files. Implement adapter first with failing then passing independent tests through genuine initialized official classes and capability-free parent bootstrap doubles; retain exact native Signer/Toolbox protection, claim journal, unit and TTL and authority checks. No dummy production server or bypass of HOLD with global SDK monkeypatch. An adapter must preserve actual native factory key/app routing and HOLD for unaccepted units; no public product publication or authority creation. Restrict production adapter to explicit accepted parent injection rather than accidentally starting live from an offline test.
Financial UNKNOWN13.994 remains, no release/retry/clear. Budget original100 same DB unchanged. Public maintenance=true/products=[] MUST remain live. Current parent manifest404906e0763dbfd75d6b64be4545817ab96eb9cef532520abcff6242236d2bb9. Source checks run before/after; protected live root bytes cannot change. Current price historical9692 expired; do not invent fresh price or call model to get one. Keep fresh price/authenticated RPC seal/generation as separately unresolved gates. Cost acceptance may fail closed; no monetary risk relaxation.
FIRST SOURCE EDIT within first6 turns, no broad architecture/research. Reuse existing ServiceRuntime and tests, add only missing adapter module/tests. Run existing34 plus new tests with immutable stdout/stderr/exit receipts, no overwrites of past logs. Explicitly enumerate remaining blockers, exact parent callable invocation, actual model and changed files in Korean report. Do not claim deployment or sales readiness; parent independently accepts final bytes and activates only once all remaining gates genuinely satisfied.'''
    exe = pathlib.Path('C:/Users/qkrgk/AppData/Local/hermes/node/node_modules/@anthropic-ai/claude-code/bin/claude.exe')
    argv = [str(exe),'-p',prompt,'--model','claude-opus-5-5','--max-turns','20','--max-budget-usd','3','--output-format','stream-json','--verbose','--permission-mode','bypassPermissions','--allowedTools','Read,Edit,Write,Bash,Glob,Grep','--disallowedTools','Agent,Task']
    write(O/'REQUEST.json',{'argv':argv,'cwd':str(R),'deadline_seconds':1500,'exe_sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'prior_receipt':str(W/'completion_receipts/result.json'),'parent_tests':str(tests)})
    env = os.environ.copy(); env['PYTHONPATH']=str(R); env['PYTHONNOUSERSITE']='1'; env['PATH']=str(R/'.venv/Scripts')+os.pathsep+env['PATH']
    stdout = (O/'stream.jsonl').open('wb'); stderr=(O/'stderr.txt').open('wb')
    p=subprocess.Popen(argv,cwd=R,env=env,stdout=stdout,stderr=stderr,stdin=subprocess.DEVNULL)
    identity={'pid':p.pid,'birth':psutil.Process(p.pid).create_time(),'cwd':str(R),'model':'claude-opus-5-5','result_path':str(O/'result.json')}
    write(O/'LAUNCH.json',identity)
    sp=D/'CONTINUOUS_SUPERVISOR_STATE.json'; state=json.loads(sp.read_text(encoding='utf-8'))
    state.update(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),phase='SOURCE_ONLY_PRODUCTION_COMPOSITION_AUTHOR_ACTIVE',authors=[identity],reason='Consumed successful exact-Opus completion and independently passed current34 fixture tests. Production start still explicitly HOLD; one new isolated adapter slice admitted. No financial or runtime activation.',next_action='Consume production_composition_20261201T0240 exact result after author exit; independently test adapter, then remaining price seal/generation and public activation gates. UNKNOWN prevents buying.',coordination_owner=owner,financial_action_taken=False,production_transition_taken=False)
    state['receipt_paths'].extend([str(tests),str(W/'completion_receipts/EXIT.json'),str(O/'LAUNCH.json')])
    write(sp,state)
    print(json.dumps({'launched':identity,'source_only':True}),flush=True)
finally:
    if lock.exists() and json.loads(lock.read_text())==owner: lock.unlink()
if p is not None:
    timed_out=False
    try: rc=p.wait(timeout=1500)
    except subprocess.TimeoutExpired:
        timed_out=True
        for child in psutil.Process(p.pid).children(recursive=True):
            try: child.terminate()
            except psutil.Error: pass
        p.terminate(); rc=p.wait(timeout=20)
    stdout.close(); stderr.close()
    result=None; init_model=None
    with (O/'stream.jsonl').open(encoding='utf-8') as f:
        for line in f:
            try: event=json.loads(line)
            except ValueError: continue
            if event.get('type')=='system' and event.get('subtype')=='init': init_model=event.get('model')
            if event.get('type')=='result': result=event
    if result is not None: write(O/'result.json',result)
    write(O/'EXIT.json',{'exit_code':rc,'timed_out':timed_out,'init_model':init_model,'result_present':result is not None,'pid':p.pid,'birth':identity['birth']})
    print(json.dumps({'exit_code':rc,'result_path':str(O/'result.json'),'init_model':init_model}),flush=True)
