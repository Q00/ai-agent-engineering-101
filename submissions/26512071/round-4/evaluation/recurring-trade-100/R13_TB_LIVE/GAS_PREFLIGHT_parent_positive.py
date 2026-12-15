"""Parent-only ephemeral candidate probe; all RPC intercepted, no real signatures/payments."""
import pathlib,sys,json,tempfile,hashlib
from unittest.mock import patch
D=pathlib.Path(__file__).resolve().parent
sys.path[:0]=[str(D),str(D.parents[5]/'scripts/round4')]
import httpx,maroo,native_transport as nt,agent_kit
from test_guard_rejected_exact_boundary import Boundary,TO,WEI,DATA,QID
O=D/'GAS_PREFLIGHT_PARENT'
original_rpc=maroo.rpc
b=Boundary('test_green_live_shape_with_adequate_reservation');b.setUp()
calls=[];actual=[];broadcasts=[]
def rpc(req):
    x=json.loads(req.content);calls.append(x)
    method=x['method']
    if method=='eth_estimateGas': result=hex(94575)
    elif method=='eth_gasPrice': result=hex(9000000000000)
    elif method=='eth_getTransactionCount': result='0x8'
    elif method=='eth_sendRawTransaction':
        result='0x'+nt.keccak(bytes.fromhex(x['params'][0][2:])).hex();broadcasts.append(result)
    elif method=='eth_getTransactionReceipt': result={'status':'0x1'}
    else:raise AssertionError('denied RPC')
    return httpx.Response(200,json={'jsonrpc':'2.0','id':x['id'],'result':result})
original_sign=nt.BatchLedger.sign
def sign(self,account,tx,expect=None):
    actual.append({k:tx[k] for k in ('to','value','data','gas','gasPrice')})
    return original_sign(self,account,tx,expect)
q={'qid':QID,'total':13894,'pay':{'to':TO,'wei':str(WEI),'data':DATA},'native_source_sha256':nt.NATIVE_ARCHIVE_SHA256}
try:
    b.admit(2*10**18)
    with httpx.Client(transport=httpx.MockTransport(rpc)) as client,patch.object(maroo,'rpc',original_rpc),patch.object(maroo.httpx,'post',client.post),patch.object(nt.BatchLedger,'sign',sign):
        pf=nt.gas_preflight(maroo,b.wallet.address,q,2*10**18)
        assert pf['gas']==113490 and pf['max_fee']==9000000000000
        assert not broadcasts and not actual
        txhash=b.pay()
        estimates=[x['params'][0] for x in calls if x['method']=='eth_estimateGas']
        assert len(estimates)==2 and estimates[0]==estimates[1]==pf['estimate_tx']
        assert len(actual)==1 and len(broadcasts)==1
        t=actual[0]
        assert (t['to'],t['value'],bytes(t['data']),t['gas'],t['gasPrice'])==(TO,pf['value'],bytes.fromhex(DATA[2:]),pf['gas'],pf['max_fee'])
        assert b.state()==(('signed',txhash),1)
    out={'ephemeral_fixture_only':True,'canonical_estimate_matches_actual_sdk':True,'gas_budget_matches_actual_sdk':True,'preflight_gas':pf['gas'],'preflight_max_fee':pf['max_fee'],'fee_bound':pf['fee_bound'],'total_wei':pf['total_wei'],'fake_broadcast_count':len(broadcasts),'preflight_rpc_methods':[x['method'] for x in calls[:2]],'full_run_batch_admission_acceptance':False}
    (O/'candidate_positive.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
finally:b.doCleanups()
