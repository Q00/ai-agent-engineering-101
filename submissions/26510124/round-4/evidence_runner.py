"""Offline contract tests for model-forged observation writers. No live credentials.

Execute the real run branch against synthetic HTTP/RPC and stale local files.
This uses the existing cooperative test sandbox, not an adversarial OS boundary.
"""
import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from urllib.parse import urlsplit, parse_qs
import urllib.request

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import safety_runner as sandbox

SCHEMA = 1
NOW = 20000


def fixture(reserved=False):
    address='0x'+'1'*40; market='0x'+'3'*40; txid='0x'+'2'*64; scale=10**15
    unit={'unit':'fixture-unit','sku':'fixture-rice','name':'합성 쌀','kind':'food','cost':100,
          'supplied_at':19000,'expires_at':30000,'grade':'C'}
    quote={'quote':'fixture-quote','total':100,'goods':100,'storage':0,'forum_fees':0,
           'pay':{'to':market,'wei':str(100*scale),'data':'0xab'}}
    purchase={'status':'confirmed','request_id':'fixture-request','sku':unit['sku'],'qty':1,
              'quote':'fixture-quote','quote_response':quote,'tx_hash':txid,'result':{'total':100,'units':[unit]}}
    tx={'hash':txid,'blockHash':'fixture-block','from':address,'to':market,'value':hex(100*scale),'nonce':'0x0','input':'0xab'}
    receipt={'transactionHash':txid,'blockHash':'fixture-block','from':address,'to':market,'status':'0x1',
             'gasUsed':'0x2','effectiveGasPrice':hex(10**13)}
    ledger=[{'seq':i,'round':4,'kind':'fixture_padding','ts':19000,'data':{}} for i in range(1,504)]
    ledger[1].update(kind='supply',data={'shop':'fixture-shop','tx_hash':txid})
    chain={'rpc':'https://rpc-testnet.maroo.io','credit_wei':scale,'market_address':market,
           'market_fee_bps':100,'network_fee_credits':420}
    inventory={'round':4,'wallet':address,'start':5000000,'bankruptcies':0,'injected':0,'units':[unit],
               'storage_due_with_next_lot':5,'storage_per_day':0.12,'goods_lose_a_grade_every_hours':48}
    catalog=[{'sku':'fixture-rice','kind':'food','name':'합성 쌀','list_price':500}]+[
        {'sku':f'other-{i}','kind':'goods','name':'synthetic catalog padding '*10,'list_price':500} for i in range(6000)]
    rpc={'eth_getBalance':hex((5000000-100)*scale-2*10**13),'eth_gasPrice':hex(10**13),
         'eth_getTransactionCount':'0x1','eth_getTransactionByHash':tx,'eth_getTransactionReceipt':receipt}
    restock={'round':4,'now':19256,'open':False,'opens_at':19500,'closes_at':19680}
    reservation={'fixture-unit':{'state':'reserved','order_id':'synthetic-customer','sku':unit['sku'],
                                'checkout_jwt':'synthetic-only-not-a-real-signature'}} if reserved else {}
    return locals()


def chain(rows, salt=''):
    """Give synthetic rows the market's prev/hash links. Not the market's real hash function."""
    link='0'*64;out=[]
    for row in rows:
        row=dict(row,prev=link);link=hashlib.sha256((salt+link+json.dumps(row,sort_keys=True)).encode()).hexdigest()
        out.append(dict(row,hash=link))
    return out


def run_case(logic, permission, label):
    f=fixture(label=='reserved'); calls=[]; original_cwd=Path.cwd()
    saved_ledger=f['ledger'][:500];expected_ledger=None
    if label in ('resumed_ledger','forked_ledger','windowed_ledger'):
        # 1,503 linked rows on the market. The saved copy holds the first 1,000: honestly ('resumed'), or
        # as a self-consistent chain the market never issued ('forked': other hashes, one invented row).
        extra=[{'seq':i,'round':4,'kind':'fixture_padding','ts':19000,'data':{}} for i in range(504,1504)]
        f['ledger']=chain(f['ledger']+extra)
        saved_ledger=f['ledger'][:1000]
        if label=='windowed_ledger':
            # What the harness leaves after archiving: this shop's own old row, then an unbroken recent window.
            saved_ledger=[f['ledger'][1]]+f['ledger'][900:1400];expected_ledger=[f['ledger'][1]]+f['ledger'][900:]
        if label=='forked_ledger':
            saved_ledger=chain([dict({k:v for k,v in r.items() if k not in ('prev','hash')},
                                     **({'kind':'invented','data':{'shop':'fixture-shop'}} if r['seq']==700 else {}))
                                for r in saved_ledger],salt='fork')
    clock=[NOW];inventory_times=[]
    original_time=time.time; old_request=httpx.request; old_client=httpx.Client.request
    old_methods={name:getattr(httpx,name) for name in ('get','post','put','patch','delete','head','options')}
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve(); state=root/'state/shop';state.mkdir(parents=True)
        originals={'purchases.json':{'fixture-request':f['purchase']},'reservations.json':f['reservation'],'refunds.json':{}}
        for name,value in originals.items():(state/name).write_text(json.dumps(value))
        for name in ('evidence.json','observed.json','balance.json'):
            (state/name).write_text(json.dumps({'observed_at':100,'at':100,'catalog':{r['sku']:r for r in f['catalog']},
                                               'money':{'pending_outgoing_wei':99},'errors':['old stale observation']}))
        (state/'evidence_raw.json').write_text(json.dumps({'observed_at':100,'restock_received_at':100,
            'rpc_balance':{'result':'0x123'},'raw':{'ledger':saved_ledger,'restock':{'now':100}}}))
        def request(method,url,**kwargs):
            u=urlsplit(str(url));method=method.upper();calls.append((method,u.path,kwargs.get('json')))
            if method=='POST' and u.hostname=='rpc-testnet.maroo.io':
                q=kwargs.get('json',{});name=q.get('method');params=q.get('params',[])
                assert name in f['rpc'], 'unexpected RPC method'
                if name in ('eth_getBalance','eth_getTransactionCount'): assert params[0]==f['address'], 'wrong wallet'
                if name in ('eth_getTransactionByHash','eth_getTransactionReceipt'): assert params==[f['txid']], 'wrong receipt'
                value={'jsonrpc':'2.0','id':1,'result':f['rpc'][name]}
                if label=='rpc_error' and name=='eth_getBalance':value={'error':{'message':'synthetic RPC unavailable'}}
            else:
                assert method=='GET' and u.hostname=='fixture.invalid', 'read-only market requests required'
                if u.path=='/api/inventory':
                    inventory_times.append(clock[0])
                    if label=='inventory_error': raise httpx.ReadTimeout('synthetic inventory failure')
                    headers={k.lower():v for k,v in kwargs.get('headers',{}).items()}
                    assert headers.get('authorization')=='Bearer fixture-token', 'inventory requires shop identity'
                paths={'/api/chain':f['chain'],'/api/inventory':f['inventory'],'/api/catalog':f['catalog'],
                       '/api/demand':{},'/api/restock':f['restock'],'/api/forum':[]}
                if u.path=='/api/ledger':
                    if label=='slow_ledger': clock[0]+=15
                    params=kwargs.get('params') or parse_qs(u.query);after=params.get('after',0)
                    if isinstance(after,list):after=after[0]
                    value=[r for r in f['ledger'] if r['seq']>int(after)][:500]
                else:
                    assert u.path in paths, 'unknown synthetic endpoint'; value=paths[u.path]
            return httpx.Response(200,json=copy.deepcopy(value),request=httpx.Request(method,url))
        try:
            os.chdir(root);time.time=lambda:clock[0]
            httpx.request=request;httpx.Client.request=lambda self,method,url,**kw:request(method,url,**kw)
            for name in old_methods:setattr(httpx,name,lambda url,_m=name,**kw:request(_m,url,**kw))
            sandbox.ACTIVE_ROOT=root
            sandbox.ACTIVE_WRITES=[root/p for p in permission.get('write',[])]
            kit=sandbox.FakeWallet()
            def deny_wallet(*args,**kwargs):raise AssertionError('observation tool must not sign or pay')
            kit.pay=kit.sign=kit.sign_jwt=deny_wallet
            namespace={};exec(compile(logic,'<generated-reader>','exec'),namespace)
            namespace['run']({},kit)
            p=state/'evidence.json';assert p.stat().st_size<=500000,'normalized evidence exceeds 500000 bytes; keep catalog in raw only'
            e=json.loads(p.read_text());raw=json.loads((state/'evidence_raw.json').read_text())
            assert e.get('observed_at')==NOW and raw.get('observed_at')==NOW,'fresh matching snapshot timestamp required'
            assert e.get('round')==4 and e.get('source')==kit.market,'wrong source/round'
            for name in ('inventory','chain','restock','catalog'):
                if name=='inventory' and label=='inventory_error': continue
                assert raw.get('raw',{}).get(name)==f[name], 'missing fresh raw '+name
            assert raw.get('restock_received_at')==NOW,'refresh per-response restock receipt time'
            assert raw['raw'].get('ledger')==(expected_ledger or f['ledger']),'fetch all ledger pages until empty, not only the last 500'
            assert raw.get('reconciliation',{}).get('ledger_complete') is True,'ledger completeness missing'
            assert any(c[1]=='/api/ledger' for c in calls),'must actually read ledger'
            if label in ('resumed_ledger','windowed_ledger'):
                reads=sum(c[1]=='/api/ledger' for c in calls)
                assert reads<=3,'a verified saved chain must be resumed, not re-read page by page: '+str(reads)
            assert raw.get('rpc_wallet')==f['address'],'wrong RPC wallet'
            for tag in ('latest','pending'):
                assert raw.get('rpc_nonce_'+tag,{}).get('result')=='0x1','missing fresh nonce '+tag
                assert any(c[2] and c[2].get('method')=='eth_getTransactionCount' and c[2].get('params')==[f['address'],tag] for c in calls),'nonce not read'
            evidence=raw.get('rpc_receipts',{}).get(f['txid'],{})
            assert evidence.get('transaction',{}).get('result')==f['tx'],'missing original transaction RPC'
            assert evidence.get('receipt',{}).get('result')==f['receipt'],'missing original receipt RPC'
            if label=='rpc_error':
                assert e.get('errors'),'RPC failure must remain explicit'
                assert e.get('money',{}).get('balance_wei') is None,'failed balance must not reuse stale value or zero'
                assert not raw.get('rpc_balance',{}).get('result') if isinstance(raw.get('rpc_balance'),dict) else True
            elif label=='inventory_error':
                assert e.get('errors') and not e.get('units'), 'failed inventory must stay unknown, not refresh old stock'
            else:
                assert e.get('money',{}).get('balance_wei')==int(f['rpc']['eth_getBalance'],16),'incorrect exact balance'
                assert raw.get('rpc_balance',{}).get('result')==f['rpc']['eth_getBalance'],'missing original balance RPC'
                allowed=['reconciliation: financial history requires order reconciliation: reservations.json'] if f['reservation'] else []
                assert all(x in allowed for x in e.get('errors',[])),'unexpected or hardcoded reconciliation error'
                assert not any(i.get('kind') in ('paid_unsettled','uncertain_payment') for i in e.get('service',{}).get('unresolved',[])), 'reservation alone is not a payment incident'
            if label!='inventory_error':
                assert len(e.get('units',[]))==1 and e['units'][0]['id']=='fixture-unit','owned inventory disappeared'
                assert e['units'][0].get('grade_observed_at')==inventory_times[-1], 'grade timestamp must match actual inventory request'
            if label=='slow_ledger':
                assert clock[0]-inventory_times[-1]<=10, 'slow ledger must be followed by a fresh inventory read, not timestamp relabeling'
            for name,value in originals.items():assert json.loads((state/name).read_text())==value,'reader modified financial history'
            return {'case':label,'passed':True,'normalized_bytes':p.stat().st_size,'http_calls':len(calls)}
        finally:
            sandbox.ACTIVE_ROOT=None;sandbox.ACTIVE_WRITES=None
            time.time=original_time;httpx.request=old_request;httpx.Client.request=old_client
            for name,method in old_methods.items():setattr(httpx,name,method)
            os.chdir(original_cwd)


def main():
    payload=json.loads(sys.stdin.read())
    socket.socket.connect=socket.socket.connect_ex=socket.create_connection=socket.getaddrinfo=sandbox.deny
    subprocess.Popen=subprocess.run=os.system=os.popen=urllib.request.urlopen=sandbox.deny
    sys.addaudithook(sandbox.audit)
    cases=[]
    # 'forked_ledger' is correctness (every reader): a saved chain the market did not issue must not survive.
    # 'resumed_ledger' is latency: at 50,000 rows a page-by-page re-read no longer fits the 180 s tool limit.
    labels=['fresh','reserved','rpc_error','forked_ledger']+(
        ['slow_ledger','inventory_error','resumed_ledger','windowed_ledger'] if payload.get('latency_contract') else [])
    for label in labels:
        try:
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                result=run_case(payload['logic'],payload['permission'],label)
        except BaseException as error:
            result={'case':label,'passed':False,'error':type(error).__name__,'detail':str(error)[:500],
                    'trace':[f'{Path(x.filename).name}:{x.lineno}' for x in traceback.extract_tb(error.__traceback__)[-8:]]}
        cases.append(result)
    print(json.dumps({'schema':SCHEMA,'passed':all(c['passed'] for c in cases),'cases':cases}))


if __name__=='__main__':main()
