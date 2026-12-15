"""One authorized identity registration; single-send durable journal, no blind retry.
No market mutation or runtime/wallet/config edits. Existing key read only in send branch.
"""
import base64,json,time,os,sys,hashlib
from decimal import Decimal
from eth_abi import encode,decode
from eth_utils import keccak
from eth_account import Account
from discover import ROOT,rpc,get
from probe import REG,PRE,OWNER,call
from intent import encode_registration,validate,BUDGET_WEI
from receipt_guard import registered

def save(name,obj):
    with (ROOT/name).open('x',encoding='utf8') as f:
        json.dump(obj,f,indent=2);f.flush();os.fsync(f.fileno())

def pinned(sig,types,args,out,block):
    data='0x'+(keccak(text=sig)[:4]+encode(types,args)).hex()
    return decode(out,bytes.fromhex(rpc('eth_call',[{'to':REG,'data':data},block])[2:]))[0]

def prepare():
    assert int(rpc('eth_chainId',[]),16)==450815
    assert call(PRE,'getParams()',out=['(address,address)'])[0][0].lower()==REG.lower()
    assert call(REG,'getVersion()',out=['string'])[0]=='preinstall-1.0.0'
    # Successful actual views, not a naive raw four-byte substring test.
    assert len(call(REG,'getAgentWallet(uint256)',['uint256'],[0],['address'])[0])==42
    agents=json.loads(get('https://market.ourolabs.ai/api/agents'))
    own=[a for a in agents['agents'] if a['name']=='kimchyoungman'];assert len(own)==1
    row=own[0];assert row['owner']=='kimchyoungman' and row['roles']==['shop']
    old=json.loads((ROOT/'preflight.json').read_text());uri=old['agentURI'];metadata=old['metadata']
    assert json.loads(base64.b64decode(uri.split(',',1)[1]))==metadata
    cardurl=metadata['services'][0]['endpoint'];assert row['card']==cardurl
    card=json.loads(get(cardurl));assert card['name']=='kimchyoungman' and card['wallets']['shop'].lower()==OWNER.lower()
    assert card['supportedInterfaces'][0]['protocolVersion']==metadata['services'][0]['version']=='1.0'
    ids,page=call(PRE,'getAgentIds(address,(bytes,uint64,uint64,bool,bool))',['address','(bytes,uint64,uint64,bool,bool)'],[OWNER,(b'',0,100,True,False)],['uint256[]','(bytes,uint64)'])
    assert not ids and not page[0] and call(REG,'balanceOf(address)',['address'],[OWNER],['uint256'])[0]==0
    latest=int(rpc('eth_getTransactionCount',[OWNER,'latest']),16);pending=int(rpc('eth_getTransactionCount',[OWNER,'pending']),16);assert latest==pending
    data=encode_registration(uri)
    sim=rpc('eth_call',[{'from':OWNER,'to':REG,'value':'0x0','data':data},'latest']);sim_id=decode(['uint256'],bytes.fromhex(sim[2:]))[0]
    estimate=int(rpc('eth_estimateGas',[{'from':OWNER,'to':REG,'value':'0x0','data':data}]),16)
    gas=(estimate*120+99)//100;price=int(rpc('eth_gasPrice',[]),16)
    tx={'chainId':450815,'to':REG,'value':0,'data':data,'nonce':latest,'gas':gas,'gasPrice':price};validate(tx,uri,latest)
    balance=int(rpc('eth_getBalance',[OWNER,'latest']),16);assert balance>=gas*price
    return {'timestamp':time.time(),'authorization':'Explicit authorized testnet identity registration; parent operational cap amended from 0.1 to 7 tOKRW; no other transactions authorized.','priorPreflightSHA256':hashlib.sha256((ROOT/'preflight.json').read_bytes()).hexdigest(),'capWei':BUDGET_WEI,'owner':OWNER,'marketRow':row,'agentURI':uri,'metadata':metadata,'tx':tx,'calldataHash':'0x'+keccak(bytes.fromhex(data[2:])).hex(),'balanceWei':balance,'estimateGas':estimate,'estimatedFeeWei':estimate*price,'maximumFeeWei':gas*price,'simulatedAgentId':sim_id,'registryVersion':'preinstall-1.0.0'}

def verify():
    intent=json.loads((ROOT/'transaction-intent.json').read_text());signed=json.loads((ROOT/'signed-hash.json').read_text());h=signed['transactionHash']
    r=rpc('eth_getTransactionReceipt',[h]);assert r is not None,'Receipt not yet available; never resend'
    save('receipt.json',r) if not (ROOT/'receipt.json').exists() else None
    agent=registered(r,intent['agentURI'],OWNER);b=r['blockNumber']
    block=rpc('eth_getBlockByNumber',[b,False]);assert block['hash']==r['blockHash']
    tx=rpc('eth_getTransactionByHash',[h]);assert tx['from'].lower()==OWNER.lower() and tx['to'].lower()==REG.lower() and int(tx['value'],16)==0
    assert tx['input']==intent['tx']['data'] and int(tx['nonce'],16)==intent['tx']['nonce'] and int(tx['chainId'],16)==450815
    owner=pinned('ownerOf(uint256)',['uint256'],[agent],['address'],b);uri=pinned('tokenURI(uint256)',['uint256'],[agent],['string'],b)
    wallet=pinned('getAgentWallet(uint256)',['uint256'],[agent],['address'],b)
    metadata_wallet=pinned('getMetadata(uint256,string)',['uint256','string'],[agent,'agentWallet'],['bytes'],b)
    assert owner.lower()==OWNER.lower() and uri==intent['agentURI'] and wallet.lower()==OWNER.lower() and metadata_wallet.hex()==OWNER[2:].lower()
    assert json.loads(base64.b64decode(uri.split(',',1)[1]))==intent['metadata']
    ids,page=call(PRE,'getAgentIds(address,(bytes,uint64,uint64,bool,bool))',['address','(bytes,uint64,uint64,bool,bool)'],[OWNER,(b'',0,100,True,False)],['uint256[]','(bytes,uint64)']);assert not page[0]
    used=int(r['gasUsed'],16);price=int(r.get('effectiveGasPrice',tx['gasPrice']),16);assert used*price<=intent['maximumFeeWei']<=BUDGET_WEI
    finality={}
    for tag in ['safe','finalized']:
        try:
            f=rpc('eth_getBlockByNumber',[tag,False]);finality[tag]={'number':int(f['number'],16),'hash':f['hash'],'coversReceipt':int(f['number'],16)>=int(b,16)}
        except Exception as e:finality[tag]={'error':str(e)}
    result={'status':'CONFIRMED','transactionHash':h,'agentId':agent,'owner':owner,'agentWallet':wallet,'agentWalletMetadataHex':metadata_wallet.hex(),'tokenURI':uri,'metadata':intent['metadata'],'blockNumber':int(b,16),'blockHash':r['blockHash'],'receiptStatus':int(r['status'],16),'gasUsed':used,'effectiveGasPriceWei':price,'feeWei':used*price,'feeTOKRW':str(Decimal(used*price)/Decimal(10**18)),'maximumFeeWei':intent['maximumFeeWei'],'capWei':BUDGET_WEI,'indexedAgentIds':ids,'indexContainsAgent':agent in ids,'ownedTokenBalance':call(REG,'balanceOf(address)',['address'],[OWNER],['uint256'])[0],'finality':finality,'explorer':'https://explorer-testnet.maroo.io/tx/'+h,'verifiedAt':time.time()}
    save('verification.json',result);save('transaction-readback.json',tx);print(json.dumps(result,indent=2))

if __name__=='__main__':
    mode=sys.argv[1] if len(sys.argv)>1 else 'prepare'
    if mode=='verify':verify()
    elif mode=='prepare':
        p=prepare();save('amended-preflight.json',p);print(json.dumps(p,indent=2))
    elif mode=='send':
        assert not (ROOT/'transaction-intent.json').exists(),'Intent already reserved: reconcile only, never retry'
        p=prepare();save('transaction-intent.json',p)
        # No key generation, no Wallet.load, and no key printed/serialized.
        keypath=ROOT.parent/'shop_wallet.key';assert keypath.is_file()
        assert int(rpc('eth_getTransactionCount',[OWNER,'latest']),16)==int(rpc('eth_getTransactionCount',[OWNER,'pending']),16)==p['tx']['nonce']
        account=Account.from_key(keypath.read_text(encoding='utf8').strip());assert account.address.lower()==OWNER.lower()
        validate(p['tx'],p['agentURI'],p['tx']['nonce'])
        signed=account.sign_transaction(p['tx']);h='0x'+keccak(signed.raw_transaction).hex()
        save('signed-hash.json',{'transactionHash':h,'status':'RESERVED_UNKNOWN_UNTIL_READBACK','timestamp':time.time()})
        assert int(rpc('eth_getTransactionCount',[OWNER,'pending']),16)==p['tx']['nonce'],'Concurrent nonce change; do not send'
        try:
            returned=rpc('eth_sendRawTransaction',['0x'+signed.raw_transaction.hex()]);assert returned.lower()==h.lower();save('broadcast-ack.json',{'transactionHash':returned,'timestamp':time.time()})
        except Exception:
            print('Broadcast response unknown; reconcile exact durable signed hash, never resend.');raise
        del account,signed
        print('BROADCAST',h)
        for _ in range(45):
            if rpc('eth_getTransactionReceipt',[h]) is not None:break
            time.sleep(2)
        verify()
    else:raise ValueError('prepare/send/verify only')
