import json,time,os,httpx
from eth_utils import keccak

RPC='https://rpc-testnet.maroo.io'
REGISTRY='0x8004000000000000000000000000000000000001'
CHAIN_ID=450815

def selector(signature):return keccak(text=signature)[:4]
def word(value):return int(value).to_bytes(32,'big')
def encode_string(value):
 raw=str(value).encode();pad=(32-len(raw)%32)%32
 return word(32)+word(len(raw))+raw+b'\0'*pad
def encode_uint_string(number,value):
 raw=str(value).encode();pad=(32-len(raw)%32)%32
 return word(number)+word(64)+word(len(raw))+raw+b'\0'*pad
def call_data(signature,*args):
 if signature=='register(string)':body=encode_string(args[0])
 elif signature=='setAgentURI(uint256,string)':body=encode_uint_string(args[0],args[1])
 elif signature in ('ownerOf(uint256)','tokenURI(uint256)'):body=word(args[0])
 elif signature=='balanceOf(address)':body=b'\0'*12+bytes.fromhex(args[0][2:])
 else:raise ValueError('unsupported signature')
 return '0x'+(selector(signature)+body).hex()
def rpc(method,params):
 r=httpx.post(RPC,json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=20);r.raise_for_status();doc=r.json()
 if doc.get('error'):raise RuntimeError(doc['error'].get('message',str(doc['error'])))
 return doc.get('result')
def eth_call(data):
 result=rpc('eth_call',[{'to':REGISTRY,'data':data},'latest'])
 return int(result,16) if isinstance(result,str) and result.startswith('0x') else 0
def agent_uri(name,shop_url,agent_id=None):
 card=shop_url.rstrip('/')+'/.well-known/agent-card.json'
 registrations=[] if agent_id is None else [{'agentId':int(agent_id),'agentRegistry':f'eip155:{CHAIN_ID}:{REGISTRY}'}]
 registration={'type':'https://eips.ethereum.org/EIPS/eip-8004#registration-v1','name':name,'description':'Agent Market Round 4 shop with signed checkout and on-chain settlement','image':'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg"/>','services':[{'name':'A2A','endpoint':card,'version':'1.0'}],'x402Support':False,'active':True,'registrations':registrations,'supportedTrust':['reputation']}
 raw=json.dumps(registration,ensure_ascii=False,separators=(',',':'))
 import base64
 return 'data:application/json;base64,'+base64.b64encode(raw.encode()).decode(),card
def load_state():
 try:
  with open('erc8004-identity.json',encoding='utf-8') as f:return json.load(f)
 except (OSError,ValueError):return {}
def save_state(doc):
 with open('erc8004-identity.json.tmp','w',encoding='utf-8') as f:json.dump(doc,f,ensure_ascii=False,separators=(',',':'));f.flush();os.fsync(f.fileno())
 os.replace('erc8004-identity.json.tmp','erc8004-identity.json')
def owned_ids(address):
 balance=eth_call(call_data('balanceOf(address)',address))
 if balance<=0:return []
 topic0='0x'+keccak(text='Transfer(address,address,uint256)').hex();to_topic='0x'+'0'*24+address[2:].lower()
 out=[]
 latest=int(rpc('eth_blockNumber',[]),16)
 end=latest
 while end>=0 and len(out)<balance:
  start=max(0,end-9999)
  logs=rpc('eth_getLogs',[{'address':REGISTRY,'fromBlock':hex(start),'toBlock':hex(end),'topics':[topic0,None,to_topic]}]) or []
  for row in logs:
   topics=row.get('topics',[])
   if len(topics)>=4:out.append(int(topics[3],16))
  end=start-1
 return list(dict.fromkeys(out))
def tx_agent_id(tx_hash):
 receipt=rpc('eth_getTransactionReceipt',[tx_hash]) or {}
 registered='0x'+keccak(text='Registered(uint256,string,address)').hex()
 for row in receipt.get('logs',[]):
  topics=row.get('topics',[])
  if row.get('address','').lower()==REGISTRY.lower() and len(topics)>=2 and topics[0].lower()==registered.lower():return int(topics[1],16)
 return None
def run(args,kit):
 mode=args.get('mode','ensure');shop_url=str(args.get('shop_url') or kit.shop_url or '')
 if kit.testing:
  if mode=='test_encode':return {'register':call_data('register(string)',args.get('uri','x')),'update':call_data('setAgentURI(uint256,string)',args.get('agent_id',1),args.get('uri','x'))}
  if mode=='test_uri':
   uri,card=agent_uri(args.get('name','shop'),shop_url);return {'uri':uri,'card':card}
 if not shop_url.startswith('https://'):return {'ok':False,'reason':'public_https_shop_url_required'}
 address=kit.address('shop');state=load_state();uri,card=agent_uri(kit.name,shop_url,state.get('agent_id'))
 agent_id=state.get('agent_id')
 if not isinstance(agent_id,int):
  ids=owned_ids(address)
  agent_id=ids[-1] if ids else None
 if mode=='status':return {'ok':True,'registered':agent_id is not None,'agent_id':agent_id,'registry':REGISTRY,'chain_id':CHAIN_ID,'card':card}
 if agent_id is None:
  tx=kit.pay(REGISTRY,0,call_data('register(string)',uri),'shop');agent_id=tx_agent_id(tx)
  if agent_id is None:return {'ok':False,'reason':'registered_event_not_found','tx_hash':tx}
  final_uri,card=agent_uri(kit.name,shop_url,agent_id)
  update_tx=kit.pay(REGISTRY,0,call_data('setAgentURI(uint256,string)',agent_id,final_uri),'shop')
  state={'schema':1,'agent_id':agent_id,'uri':final_uri,'card':card,'tx_hash':tx,'uri_tx_hash':update_tx,'updated_at':time.time()};save_state(state)
  return {'ok':True,'action':'registered','agent_id':agent_id,'tx_hash':tx,'uri_tx_hash':update_tx,'registry':REGISTRY}
 uri,card=agent_uri(kit.name,shop_url,agent_id)
 if state.get('uri')!=uri:
  tx=kit.pay(REGISTRY,0,call_data('setAgentURI(uint256,string)',agent_id,uri),'shop')
  state={'schema':1,'agent_id':agent_id,'uri':uri,'card':card,'tx_hash':tx,'updated_at':time.time()};save_state(state)
  return {'ok':True,'action':'uri_updated','agent_id':agent_id,'tx_hash':tx,'registry':REGISTRY}
 state.update({'agent_id':agent_id,'uri':uri,'card':card,'updated_at':time.time()});save_state(state)
 return {'ok':True,'action':'unchanged','agent_id':agent_id,'registry':REGISTRY}

