"""Bounded registration preflight. This script cannot sign or send."""
import base64,json,time
from decimal import Decimal
from discover import rpc,get,ROOT
from probe import call,REG,PRE,OWNER
from intent import encode_registration,BUDGET_WEI
from eth_utils import keccak
card_url='https://kennedy-sciences-indicators-gcc.trycloudflare.com/.well-known/agent-card.json'
card=json.loads(get(card_url));assert card['name']=='kimchyoungman' and card['wallets']['shop'].lower()==OWNER.lower()
metadata={'type':'https://eips.ethereum.org/EIPS/eip-8004#registration-v1','name':'kimchyoungman','description':'Autonomous shop agent on the Agent Market testnet. Discovery registration only; no human identity or capability attestation.','services':[{'name':'A2A','endpoint':card_url,'version':card['supportedInterfaces'][0]['protocolVersion']}],'active':True,'x402Support':False,'supportedTrust':[]}
uri='data:application/json;base64,'+base64.b64encode(json.dumps(metadata,separators=(',',':')).encode()).decode()
assert json.loads(base64.b64decode(uri.split(',',1)[1]))==metadata
chain=int(rpc('eth_chainId',[]),16);assert chain==450815
params=call(PRE,'getParams()',out=['(address,address)'])[0];assert params[0].lower()==REG.lower()
ids,page=call(PRE,'getAgentIds(address,(bytes,uint64,uint64,bool,bool))',['address','(bytes,uint64,uint64,bool,bool)'],[OWNER,(b'',0,100,True,False)],['uint256[]','(bytes,uint64)'])
assert not page[0], 'Pagination unresolved'
balance_owned=call(REG,'balanceOf(address)',['address'],[OWNER],['uint256'])[0]
result={'timestamp':time.time(),'chainId':chain,'registry':REG,'owner':OWNER,'registryParams':params,'registryVersion':call(REG,'getVersion()',out=['string'])[0],'ownedIds':ids,'ownedTokenBalance':balance_owned,'metadata':metadata,'agentURI':uri,'calldataHash':'0x'+keccak(bytes.fromhex(encode_registration(uri)[2:])).hex(),'balanceWei':int(rpc('eth_getBalance',[OWNER,'latest']),16),'latestNonce':int(rpc('eth_getTransactionCount',[OWNER,'latest']),16),'pendingNonce':int(rpc('eth_getTransactionCount',[OWNER,'pending']),16),'gasPriceWei':int(rpc('eth_gasPrice',[]),16),'safetyBudgetWei':BUDGET_WEI,'sent':False,'signed':False}
assert not ids and not balance_owned,'Existing registration: do not duplicate'
data=encode_registration(uri)
result['estimateGas']=int(rpc('eth_estimateGas',[{'from':OWNER,'to':REG,'value':'0x0','data':data}]),16)
result['estimatedFeeWei']=result['estimateGas']*result['gasPriceWei']
result['gasLimitWith20pctMargin']=(result['estimateGas']*120+99)//100
result['maxFeeWithMarginWei']=result['gasLimitWith20pctMargin']*result['gasPriceWei']
result['estimatedFeeTOKRW']=str(Decimal(result['estimatedFeeWei'])/Decimal(10**18))
result['maxFeeWithMarginTOKRW']=str(Decimal(result['maxFeeWithMarginWei'])/Decimal(10**18))
result['status']='BLOCKED_GAS_SAFETY_BUDGET' if result['maxFeeWithMarginWei']>BUDGET_WEI else 'PREFLIGHT_ONLY'
result['walletGetterSelectorPresent']=keccak(text='getAgentWallet(uint256)')[:4] in bytes.fromhex(rpc('eth_getCode',[REG,'latest'])[2:])
(ROOT/'preflight.json').write_text(json.dumps(result,indent=2),encoding='utf8')
(ROOT/'metadata.json').write_text(json.dumps(metadata,indent=2),encoding='utf8')
(ROOT/'agent-card-snapshot.json').write_text(json.dumps(card,indent=2),encoding='utf8')
print(json.dumps({k:v for k,v in result.items() if k not in ['metadata','agentURI']},indent=2))
