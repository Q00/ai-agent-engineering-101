"""Read-only rule/provenance/ledger/RPC evidence; never signs or pays."""
import json,hashlib,pathlib,httpx,base64
from eth_account import Account
from eth_account.messages import encode_defunct
ROOT=pathlib.Path(__file__).resolve().parents[3];OUT=pathlib.Path(__file__).resolve().parent
c=httpx.Client(timeout=35)
s=json.loads((ROOT/'checkout_state_v3.json').read_text());rec=s['reservations']['q4'];jwt=rec['jwt'];h,p,sig=jwt.split('.')
dec=lambda t:base64.urlsafe_b64decode(t+'='*(-len(t)%4))
report={'jwt_sha256':hashlib.sha256(jwt.encode()).hexdigest(),'recovered_signer':Account.recover_message(encode_defunct(text=h+'.'+p),signature=dec(sig)),'payload_matches_record':json.loads(dec(p))==rec['payload'],'ledger':{},'provenance':{}}
rows=[];after=0
for batch in range(30):
 r=c.get('https://market.ourolabs.ai/api/ledger',params={'after':after});r.raise_for_status();data=r.json();assert isinstance(data,list)
 (OUT/('ledger-batch-%02d.json'%batch)).write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
 if not data:break
 assert min(x['seq'] for x in data)>after
 rows.extend(data);after=max(x['seq'] for x in data)
 if len(data)<500:break
unique={x['seq']:x for x in rows};ordered=sorted(unique.values(),key=lambda x:x['seq'])
matched=[x for x in ordered if any(t in json.dumps(x,ensure_ascii=False) for t in ['kimchyoungman','u-668328692249',report['jwt_sha256']])]
report['ledger']={'count':len(ordered),'first_seq':ordered[0]['seq'],'last_seq':ordered[-1]['seq'],'reached_tail':len(data)<500,'matching_entries':matched,'limitation':'Public sealed settlements can hide unit/hash. No absence-of-all-payments claim.'}
react=[json.loads(x) for x in (ROOT/'logs/react.jsonl').read_text(encoding='utf-8').splitlines()]
origin=next(x for x in react if x.get('ts')==1795566651)
test=origin['args']['test'];(OUT/'origin-failed-forge-test.py.txt').write_text(test,encoding='utf-8')
report['provenance']={'origin_ts':origin['ts'],'origin_action':origin['action'],'origin_tool':origin['args']['name'],'origin_test_sha256':hashlib.sha256(test.encode()).hexdigest(),'q4_present_in_test':'q4' in test,'origin_observation':origin.get('observation'),'all_react_actions_after_issue':{a:sum(x.get('action')==a and x.get('ts',0)>=1795566651 for x in react) for a in sorted(set(x.get('action','') for x in react))},'limitation':'Private forge origin evidenced; logs are not proof of universal non-delivery.'}
chain=json.loads((OUT/'source-chain.json').read_text());rpc=chain['rpc'];addr=report['recovered_signer']
responses={}
for i,(method,params) in enumerate([('eth_chainId',[]),('eth_blockNumber',[]),('eth_getBalance',[addr,'latest']),('eth_getTransactionCount',[addr,'latest'])]):
 r=c.post(rpc,json={'jsonrpc':'2.0','id':i,'method':method,'params':params});r.raise_for_status();responses[method]=r.json()
report['rpc_read_only']=responses
(OUT/'protocol-provenance-readback.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'jwt_signature_valid':report['recovered_signer'].lower()=='0x8677be9b47622ab64b74c25f56bac5777f2a0ce2','jwt_hash':report['jwt_sha256'],'ledger_count':len(ordered),'matching_ledger_count':len(matched),'rpc':responses},ensure_ascii=True,indent=2))
