"""Independent parent acceptance of saved Opus bytes; no live I/O/payment."""
import pathlib,sys,json,subprocess,os,hashlib,inspect,traceback
D=pathlib.Path(__file__).resolve().parent
R=D.parents[2]
O=D/'GAS_PREFLIGHT_PARENT'
PY=R/'.venv/Scripts/python.exe'
repo=R.parents[2]
sys.path[:0]=[str(D),str(repo/'scripts/round4')]
import native_transport as nt
import maroo,httpx
from unittest.mock import patch
from test_guard_rejected_exact_boundary import TO,WEI,DATA,QID,LIVE_MAX_GAS_WEI
calls=[]
def rpc(req):
    b=json.loads(req.content); calls.append(b)
    values={'eth_estimateGas':hex(94575),'eth_gasPrice':hex(9000000000000)}
    if b['method'] not in values: raise AssertionError('nonreadonly RPC')
    return httpx.Response(200,json={'jsonrpc':'2.0','id':b['id'],'result':values[b['method']]})
q={'qid':QID,'total':13894,'pay':{'to':TO,'wei':str(WEI),'data':DATA},'native_source_sha256':nt.NATIVE_ARCHIVE_SHA256}
result={'candidate_direct_preflight':{},'calls':calls,'runs':[]}
with httpx.Client(transport=httpx.MockTransport(rpc)) as client,patch.object(maroo.httpx,'post',client.post):
    try:
        nt.gas_preflight(maroo,TO,q,LIVE_MAX_GAS_WEI)
        result['candidate_direct_preflight']={'unexpected_success':True}
    except Exception as e:
        result['candidate_direct_preflight']={'exception_type':type(e).__name__,'message':str(e),'traceback':traceback.format_exc()}
env=dict(os.environ);env['PATH']=str(PY.parent)+os.pathsep+env.get('PATH','')
for label,mods in [('candidate_regression45',['test_owner_batch','test_hold_run_approved_sdk']),('candidate_exact10',['test_guard_rejected_exact_boundary'])]:
    argv=[str(PY),'-m','unittest',*mods,'-v']
    p=subprocess.run(argv,cwd=D,env=env,text=True,capture_output=True)
    (O/(label+'.stdout.txt')).write_text(p.stdout,encoding='utf-8')
    (O/(label+'.stderr.txt')).write_text(p.stderr,encoding='utf-8')
    result['runs'].append({'label':label,'argv':argv,'cwd':str(D),'exit_code':p.returncode})
result['candidate_sha256']={n:hashlib.sha256((D/n).read_bytes()).hexdigest() for n in ('owner_batch.py','native_transport.py','gas_receipts.py')}
(O/'candidate_independent.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
