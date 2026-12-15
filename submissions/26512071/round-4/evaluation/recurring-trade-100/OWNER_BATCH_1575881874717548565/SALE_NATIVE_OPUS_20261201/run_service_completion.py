"""Single exact-model author invocation; finite deadline, immutable receipts."""
import hashlib,json,os,subprocess,threading,time
from pathlib import Path
H=Path(__file__).resolve().parent
R=H.parents[3]
launch=json.loads((H/'SERVICE_LAUNCH.json').read_text(encoding='utf-8'))
exe=Path(launch['argv'][0])
assert hashlib.sha256(exe.read_bytes()).hexdigest()==launch['executable_sha256'],'native exe SHA mismatch'
OUT=H/'completion_receipts'; OUT.mkdir(exist_ok=False)
prompt=r'''Continue the EXISTING sale_service.py to a genuinely executable deployment candidate. Sole author exact claude-opus-5-5. ONE invocation max30 turns/$3; NO fallback, subagents, other inference, or git commands. FIRST SOURCE EDIT within first EIGHT author turns. Read SERVICE_PARENT_CONTRACT_CORRECTIONS.md FIRST, then existing sale_service.py/test_sale_service.py and targeted original contracts. Do NOT repeat prior cost archaeology or rewrite another architecture. Strict test-first RED then minimal edit then GREEN per slice. Save logs and Korean report exact argv in completion_receipts.
Root C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4. Owned writable: evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201 ONLY (existing/new source/tests/candidate clones/fixtures). Interpreter Root/.venv/Scripts/python.exe. No other authors. Root decision/hold/price_reader/core/source approvals, wallet/actor/tunnel/cron/financial files and original native business/permission/certificates MUST NOT change. Do not run any liveModel/JWT/quote/pay/sign/settle/join. Public official GET only if network needed. Ephemeral keys/fakeRPC only. No secrets/raw JWT/private keys in outputs. Parent ONLY final live application. Avoid Root swaps; if genuinely required exact PID+birth exclusive transition lock, byte backup, source protection and finally restore, but prefer isolated clones.
CURRENT correction: parent inventory bridge now preserves fields and root manifest is 404906e0763dbfd75d6b64be4545817ab96eb9cef532520abcff6242236d2bb9. Current HOLD actor proc_26891d878908. Due5296 at observed1796059204 is HISTORICAL NOT default/current. storage_per_day=.12, goods costs3190 and7742; food not base. Exact selected SKU Ge7c7a1f6/unit u-dd53f4c44960/current C. Cost proof parent independent supplier binding and fresh chain cert verification verify actual paid+gas8757.175. No new investigations of already verified proof. Original 26 tests parent independently passed.
DELIVER THESE VERTICAL SLICES using existing HTTP -> SDK Toolbox -> ORIGINAL forge_runner -> HTTP Signer:
1. start must actually start a server/compose existing original PARENT_HOLD_LAUNCH bootstrap, NOT copy activation and exit. Executable CLI entrypoint. Default HOLD and preserve original dynamic card identity/interfaces/wallets. Explicit Parent activation public GET card must show only selected one SKU/current C/exact native price, not remain products[]. Correct actual A2A typed schema; unsupported ordinary conversation must honest defer/reject not unconditional fake-sale-success. Offline CLI subprocess positive through actual SDK HTTP + rollback ACK required.
2. Executable Parent fresh official price provider: existing localhost prices RPC with seal verification OR already verified sealed proposal input -> original native price producer -> native price_reader consumer ACTUALLY RUN. Exact original Model price, original TTL, exact unit/SKU; no manual/default price and no TTL renewal. Old9692/18550 expired/fixture only. Preserve readOnly artifact publication=false; separate Parent activation. Reject old source, wrongto, forged/missing move, SKU/grade mismatch, expired, arbitrary caller JWT. Never alter readOnly collector. Provide atomic generation publication+rollback code if needed, preserve original records, no real Root publication by child. Shape-only consumer proof insufficient.
3. Authority NOT opened_by='parent': private parent-only HMAC or existing signed authority bound exact Root/wallet/publicURL/SDK+owned source closure/generation. Missing/tampered/foreign root/source drift fail closed. Fixture mode cannot bypass realRoot/official market/realwallet. Cross-OS all services shared atomic unit claim + pre-sign durable journal. No crash/stalelock automatic steal. Preserve signed obligations indefinitely. Same task never signs twice: exact result or explicit rejection. Do NOT reset financial budget DB/nonce.
4. Replace false DUE_CONTRACT_VERIFIED blocker and wrong due keys with real contract fields. Whole shop due is conservative unit UPPER BOUND, not verified allocation. Fresh storage_due_with_next_lot + storage_per_day + goods cost + conservative response/sign/handoff elapsed-time buffer, actual maroo SDK seller fees -> positive current handoff net. Missing due !=0, future storage !=0, due5296 never constant. Recheck fresh inventory/current C/cost bounds/price/source BEFORE SIGN and immediately BEFORE JWT HANDOFF. Drift withholds JWT while preserving signed obligation. Unsupported contract guarantees explicitly disclosed; no fake Verified flag. Price TTL limits NEW issuance only; rollback cannot revoke issued JWT; no infinite-future-settlement cost guarantee.
metadata.from explicitly UNVERIFIED. Official bearer checkout buyer opens its own order AFTER JWT; settlement validates both mandates + chain sender. Do NOT add nonexistent buyer-auth/order prerequisite. Bind exact server task/unit/SKU/C/price/shopURL and preserve obligations.
Tests: use existing suite reuse, new RED evidence then actual SDK/HTTP+CLI fixture positives and negatives, concurrency subprocess, original26 regressions. Do not relax assertions to get green: update obsolete false cost-contract fixtures explicitly with corrected contract. No production app/auth key exposure. Save SOURCE_MANIFEST paths/SHA of full candidate closure, protected source before/after equality, command/stdout/stderr/exit logs. Korean final report exact executable start/provider/rollback argv (placeholders honestly if parent authority unavailable), native consumer runtime proof, deployment NOT performed, remaining blocking truth. If unable complete within cap, SAVE WORK and honest incomplete acceptance list before final. Need actual cost/result/exit monitored externally; don't invent success.
Read project AGENTS/HANDOFF if present only scoped necessary instructions. Source first edit <=8 turns. Batch targeted reads to conserve30 turns; implement tracer slices directly rather than broad survey. Existing native seam and26 tests are reusable; missing launch/provenance/provider/claim/handoff are real work.'''
argv=[str(exe),'-p',prompt,'--model','claude-opus-5-5','--max-turns','30','--max-budget-usd','3','--output-format','stream-json','--verbose','--permission-mode','bypassPermissions','--allowedTools','Read,Edit,Write,Bash,Glob,Grep','--disallowedTools','Agent,Task']
(OUT/'LAUNCH.json').write_text(json.dumps({'argv':argv,'cwd':str(R),'exe_sha256':launch['executable_sha256'],'deadline_seconds':1500},indent=2),encoding='utf-8')
env=os.environ.copy();env.pop('CLAUDECODE',None)
p=subprocess.Popen(argv,cwd=R,env=env,stdout=subprocess.PIPE,stderr=open(OUT/'stderr.txt','wb'),text=True,encoding='utf-8',errors='replace')
start=time.monotonic(); status={'pid':p.pid,'expected_model':'claude-opus-5-5','init_verified':False,'deadline_seconds':1500}
def deadline():
    if p.poll() is None:
        status['deadline_exceeded']=True
        p.kill()
t=threading.Timer(1500,deadline);t.start()
try:
    with (OUT/'stream.jsonl').open('w',encoding='utf-8') as f:
        for line in p.stdout:
            f.write(line);f.flush()
            try:e=json.loads(line)
            except ValueError:continue
            if e.get('type')=='system' and e.get('subtype')=='init':
                status['actual_model']=e.get('model')
                if e.get('model')!='claude-opus-5-5':
                    status['model_mismatch']=True;p.kill();break
                status['init_verified']=True
                (OUT/'INIT_VERIFIED.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
                print('INIT exact model verified',flush=True)
            if e.get('type')=='result':
                status['result']=e
                (OUT/'result.json').write_text(json.dumps(e,ensure_ascii=False,indent=2),encoding='utf-8')
    status['exit_code']=p.wait()
finally:
    t.cancel()
    if p.poll() is None:p.kill();p.wait()
    status['elapsed_seconds']=time.monotonic()-start
    (OUT/'EXIT.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(status,ensure_ascii=False),flush=True)
