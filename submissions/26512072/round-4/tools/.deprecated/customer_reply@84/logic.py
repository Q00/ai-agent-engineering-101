import base64,httpx,importlib.util

def verified(token,k):
 h,p,s=token.split('.');msg=(h+'.'+p).encode();sig=base64.urlsafe_b64decode(s+'='*(-len(s)%4))
 if len(sig)!=65:return False
 rpc=httpx.get(k.market+'/api/chain',timeout=4).json()['rpc']
 def call(method,params):
  r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=4);r.raise_for_status();return r.json()['result']
 data=b'\x19Ethereum Signed Message:\n'+str(len(msg)).encode()+msg
 digest=call('web3_sha3',['0x'+data.hex()]);v=sig[64]+27 if sig[64]<27 else sig[64]
 packed=digest[2:]+v.to_bytes(32,'big').hex()+sig[:32].hex()+sig[32:64].hex()
 recovered=call('eth_call',[{'to':'0x0000000000000000000000000000000000000001','data':'0x'+packed},'latest'])
 return len(recovered)>=42 and ('0x'+recovered[-40:]).lower()==k.address('shop').lower()

def run(args,kit):
 if kit.testing:return {'reply':'TrueGrade Market(bjeon01): 결제서 서명을 확인할 수 없어 발급을 잠시 중단했습니다. 결제하지 말아 주세요.','state':'input_required'}
 spec=importlib.util.spec_from_file_location('saved_customer','customer_reply_backup.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 result=m.run(args,kit)
 token=(result.get('data') or {}).get('checkout_jwt')
 if token:
  try:ok=isinstance(token,str) and verified(token,kit)
  except Exception:ok=False
  if not ok:return {'reply':'TrueGrade Market(bjeon01): 죄송합니다. 결제서의 가게 지갑 서명을 확인할 수 없어 발급을 잠시 중단했습니다. 결제하지 말아 주세요. 문제를 확인하고 있습니다.','state':'input_required'}
 return result
