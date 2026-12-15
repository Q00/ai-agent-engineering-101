"""No network or real transfer: verify consent, settlement linkage and incoming fees."""
def test(run, kit):
    import base64,json,time,sqlite3
    from pathlib import Path
    from copy import deepcopy
    from eth_account import Account
    from eth_account.messages import encode_defunct
    if not kit.testing:
        raise RuntimeError('fixture test only')
    g=run.__globals__;old_network=g['Network'];old_db=g['DB']
    partner,buyer,market,other=[Account.create() for _ in range(4)]
    broker=kit.address('shop').lower();wallet=partner.address.lower();buyer_wallet=buyer.address.lower()
    sku='G1234abcd';unit='u-123456789abc';url='https://fixture-partner.example';nonce=0
    counters={'get':0,'rpc':0};state={'entries':[], 'txs':{}, 'chain':450815,'head':60,'receipts':{}}
    class Network(old_network):
        def __init__(self):pass
        def close(self):pass
        def get(self,path):
            counters['get']+=1
            if path=='/api/shops':return {'round':4,'shops':[{'name':'fixture-partner','url':url,'pubkey':wallet}]}
            if path=='/api/chain':return {'chain_id':450815,'credit_wei':10**15,'market_address':market.address}
            if path=='/api/catalog':return [{'sku':sku,'name':'가상 배드민턴 라켓','category':'운동용품'}]
            if path.startswith('/api/ledger?after='):return deepcopy(state['entries'])
            raise RuntimeError('unexpected fixture market path')
        def rpc(self,method,params):
            counters['rpc']+=1
            if method=='eth_chainId':return hex(state['chain'])
            if method=='eth_blockNumber':return hex(state['head'])
            if method=='eth_getTransactionByHash':return deepcopy(state['txs'].get(params[0]))
            if method=='eth_getTransactionReceipt':return deepcopy(state['receipts'].get(params[0]))
            raise RuntimeError('unexpected RPC method')
    def signature(body,account):
        return base64.b64encode(bytes(account.sign_message(encode_defunct(primitive=g['canon'](body))).signature)).decode()
    def request(action,account,**fields):
        nonlocal nonce
        nonce+=1
        body=dict(schema=g['SCHEMA'],action=action,actor=account.address.lower(),broker=broker,nonce=f'fixture_nonce_{nonce:016d}',expires_at=int(time.time())+90,**fields)
        return {'payload':body,'signature':signature(body,account)}
    def invoke(args):return run(args,kit)['data']
    def failed(args,reason):
        result=invoke(args)
        if result.get('status')!='not_processed' or reason not in result.get('reason',''):
            raise RuntimeError('expected '+reason+', received '+str(result))
    def counts():
        with sqlite3.connect(g['DB']) as db:return db.execute('SELECT count(*),sum(invoice IS NOT NULL),sum(paid_tx IS NOT NULL) FROM referral').fetchone()
    g['DB']=Path('state/r4-referrals/fixture.sqlite3');g['Network']=Network
    try:
        if g['DB'].exists():raise RuntimeError('fresh fixture required')
        info=invoke({'payload':{'schema':g['SCHEMA'],'action':'describe'}})
        if info['fee_bps']!=100 or info['fee_cap_credits']!=1000:raise RuntimeError('wrong described fee')
        args=request('partner',partner,shop='fixture-partner',url=url,fee_bps=100,fee_cap=1000,agreement_until=int(time.time())+86400)
        tampered=deepcopy(args);tampered['payload']['fee_bps']=1000
        failed(tampered,'invalid_signature')
        if counters['get']!=0:raise RuntimeError('tampered request reached the network')
        if invoke(args)['status']!='partner_accepted':raise RuntimeError('partner agreement not recorded')
        if invoke(args)['status']!='partner_accepted':raise RuntimeError('idempotent partner retry failed')
        changed=deepcopy(args);changed['payload']['agreement_until']+=1;changed['signature']=signature(changed['payload'],partner)
        failed(changed,'nonce_reuse_with_different_body')
        impostor=request('partner',other,shop='fixture-partner',url=url,fee_bps=100,fee_cap=1000,agreement_until=int(time.time())+86400)
        failed(impostor,'registered_shop_mismatch')
        cert={'unit':unit,'sku':sku,'shop':'fixture-partner','kind':'goods','supplied_at':int(time.time()),'expires_at':None,'grade':'A'}
        signed_cert={'cert':cert,'sig':signature(cert,market)}
        args=request('offer',partner,shop='fixture-partner',sku=sku,unit=unit,grade='B',price_credits=300000,certificate=signed_cert)
        wrong=deepcopy(args);wrong['payload']['certificate']['cert']['sku']='G2222abcd';wrong['signature']=signature(wrong['payload'],partner)
        failed(wrong,'certificate_stock_mismatch')
        listed=invoke(args);oid=listed['offer']['id']
        discovery=invoke({'payload':{'schema':g['SCHEMA'],'action':'discover','sku':sku}})
        if len(discovery['offers'])!=1 or discovery['offers'][0]['name']!='가상 배드민턴 라켓':raise RuntimeError('offer discovery failed')
        failed(request('introduce',buyer,offer_id=oid,allow_share=False),'buyer_sharing_consent_required')
        intro_args=request('introduce',buyer,offer_id=oid,allow_share=True)
        intro=invoke(intro_args);rid=intro['referral_id']
        g['verify'](intro['introduction'],intro['signature'],broker)
        if invoke(request('introduce',buyer,offer_id=oid,allow_share=True))['referral_id']!=rid:raise RuntimeError('duplicate introduction')
        failed(request('status',other,referral_id=rid),'referral_not_authorized')
        if counts()!=(1,0,0):raise RuntimeError('introduction created invoice or receipt')
        failed(request('settle',partner,referral_id=rid,seq=123),'settlement_not_found')
        with sqlite3.connect(g['DB']) as db:created,until=db.execute('SELECT created,until FROM referral WHERE id=?',(rid,)).fetchone()
        tx='0x'+'a'*64
        entry={'seq':123,'ts':created+1,'round':4,'kind':'settle','data':{'order':'o-fixture','shop':url,'sku':sku,'unit':unit,'amount':250000,'tx_hash':tx}}
        state['entries']=[entry];state['txs'][tx]={'from':buyer_wallet,'to':wallet}
        good=deepcopy(entry)
        state['entries'][0]['ts']=created-1
        failed(request('settle',partner,referral_id=rid,seq=123),'settlement_time_or_kind_mismatch')
        state['entries']=[deepcopy(good)];state['entries'][0]['data']['unit']='u-999999999999'
        failed(request('settle',partner,referral_id=rid,seq=123),'settlement_stock_mismatch')
        state['entries']=[deepcopy(good)];state['entries'][0]['data']['sealed']='0'*64
        failed(request('settle',partner,referral_id=rid,seq=123),'sealed_sale_needs_separate_proof')
        state['entries']=[deepcopy(good)];state['txs'][tx]['from']=other.address.lower()
        failed(request('settle',partner,referral_id=rid,seq=123),'buyer_payment_identity_mismatch')
        state['txs'][tx]['from']=buyer_wallet
        invoice=invoke(request('settle',partner,referral_id=rid,seq=123))
        if invoice['status']!='fee_invoiced' or invoice['invoice']['amount_credits']!=1000:raise RuntimeError('invoice fee cap failed')
        if counts()!=(1,1,0):raise RuntimeError('invoice counted as received payment')
        repeated=invoke(request('settle',partner,referral_id=rid,seq=123))
        if repeated!=invoice:raise RuntimeError('invoice was reissued or lost its payment instructions')
        paid_tx='0x'+'b'*64
        state['txs'][paid_tx]={'from':wallet,'to':broker,'value':hex(1000*10**15),'input':invoice['pay']['data']}
        state['receipts'][paid_tx]={'status':'0x1','transactionHash':paid_tx,'blockNumber':'0x3b'}
        state['chain']=1
        failed(request('paid',partner,referral_id=rid,tx_hash=paid_tx),'wrong_chain')
        state['chain']=450815;state['txs'][paid_tx]['value']='0x1'
        failed(request('paid',partner,referral_id=rid,tx_hash=paid_tx),'wrong_service_payment_amount_or_memo')
        state['txs'][paid_tx]['value']=hex(1000*10**15);state['txs'][paid_tx]['input']='0x00'
        failed(request('paid',partner,referral_id=rid,tx_hash=paid_tx),'wrong_service_payment_amount_or_memo')
        state['txs'][paid_tx]['input']=invoice['pay']['data'];state['receipts'][paid_tx]['status']='0x0'
        failed(request('paid',partner,referral_id=rid,tx_hash=paid_tx),'transaction_not_successful')
        state['receipts'][paid_tx]['status']='0x1';state['head']=59
        failed(request('paid',partner,referral_id=rid,tx_hash=paid_tx),'confirmation_pending')
        state['head']=60
        receipt=invoke(request('paid',partner,referral_id=rid,tx_hash=paid_tx))
        if receipt['status']!='fee_received' or counts()!=(1,1,1):raise RuntimeError('verified receipt was not recorded')
        if not invoke(request('paid',partner,referral_id=rid,tx_hash=paid_tx)).get('duplicate'):raise RuntimeError('payment retry not idempotent')
        # The feature cannot pay out or mint a goods checkout: the test uses only kit.sign.
        if any(name in g['Network'].__dict__ for name in ['pay','send']):raise RuntimeError('unexpected outbound method')
    finally:
        g['DB']=old_db;g['Network']=old_network
