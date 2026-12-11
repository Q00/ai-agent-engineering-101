import base64,time,uuid,httpx,json
N=0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141
G=(0x79be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798,0x483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8)
def run(args,kit):
 def rpc(method,params):
  r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=8);r.raise_for_status();j=r.json()
  if 'error' in j: raise ValueError(str(j['error']))
  return j['result']
 def h(b):return bytes.fromhex(rpc('web3_sha3',['0x'+b.hex()])[2:])
 def pref(b):return b'\x19Ethereum Signed Message:\n'+str(len(b)).encode()+b
 def recover(d,v,r,s):return rpc('eth_call',[{'to':'0x0000000000000000000000000000000000000001','data':'0x'+d.hex()+format(v,'064x')+format(r,'064x')+format(s,'064x')},'latest'])
 def check(msg,sig):
  v=sig[64]+27 if sig[64] in (0,1) else sig[64]
  if v not in (27,28):return False
  x=recover(h(pref(msg)),v,int.from_bytes(sig[:32],'big'),int.from_bytes(sig[32:64],'big'))
  return isinstance(x,str) and len(x)==66 and x[-40:].lower()==kit.address('shop')[2:].lower()
 d=h(pref(b'positive control'));r=G[0]%N;s=(int.from_bytes(d,'big')+r)%N
 control=recover(d,27+(G[1]&1),r,s)
 m={'probe':'signature-diagnostic-v7'};raw=kit.canon(m);sig=base64.b64decode(kit.sign(m,'shop'))
 response=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10);response.raise_for_status();units=response.json()['units']
 candidates=[u for u in units if u.get('grade') in ('A','B','C') and not u.get('expires_at') and type(u.get('list_price')) is int and u['list_price']>0];candidates.sort(key=lambda u:u['list_price']);unit=candidates[0] if candidates else None
 result={'control_pass':isinstance(control,str) and control[-40:].lower()=='7e5f4552091a69125d5dfcb7b8c2659029395bdf','sign_matches':check(raw,sig)}
 if not unit:return dict(result,jwt_error='no suitable unit')
 now=int(time.time());payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':unit['sku'],'price':unit['list_price'],'task':'internal-signature-diagnostic','currency':'credits','iat':now,'unit':unit['unit'],'cert':unit['cert'],'claim':unit['grade'],'warranty_hours':0,'hold_until':now+30}
 try:
  jwt=kit.sign_jwt(payload,'shop');a,b,c=jwt.split('.');signature=base64.urlsafe_b64decode(c+'='*(-len(c)%4));body=json.loads(base64.urlsafe_b64decode(b+'='*(-len(b)%4)));result.update(jwt_matches=check((a+'.'+b).encode(),signature),hold_until=body.get('hold_until'),tested_unit=unit['unit'])
 except Exception as e:result['jwt_error']=str(e)[:300]
 return result
