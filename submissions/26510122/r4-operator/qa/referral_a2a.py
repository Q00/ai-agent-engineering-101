"""Actual SDK A2A transport and forged describe/discover; no external network."""
from pathlib import Path
import argparse,asyncio,json,sys,tempfile,subprocess,socket,time,base64
from hashlib import sha256

def main():
 p=argparse.ArgumentParser();p.add_argument('--operator',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();op=a.operator.resolve();receipt=json.loads(a.receipt.read_text());runtime=Path(receipt['runtime_path'])
 subprocess.run(['ip','link','set','lo','up'],check=True)
 if {name for _,name in socket.if_nameindex()}!={'lo'}:raise RuntimeError('isolated network required')
 sys.path[:0]=[str(runtime),str(op/'kit')]
 import agent_kit as sdk,httpx
 from referral_service_host import pinned_service,service_request
 from eth_account import Account
 root=Path(tempfile.mkdtemp(prefix='referral-a2a-',dir=op/'runtime'));root.chmod(0o700);(root/'logs').mkdir(mode=0o700)
 wallet=sdk.maroo.Wallet.from_hex(Account.create().key.hex());signer=sdk.Signer({'shop':wallet},root);sdk.mk.LOG_FILE=root/'logs/kit.log'
 ctx={'market':'https://market.ourolabs.ai','name':'outseop-r4','shop_url':'https://synthetic.invalid','addresses':{'shop':wallet.address},'tokens':{},'signer':signer}
 class Box(sdk.Toolbox):
  normal=0
  def handler(self,kind):return 'a2a_info' if kind=='a2a' else None
  def call(self,name,args):
   if service_request(args.get('data')):return {'ok':True,'result':invoke(args['data'])}
   self.normal+=1;return {'ok':True,'result':{'reply':'normal fixture response','state':'completed'}}
 box=Box(root,ctx);record=json.loads((runtime/'HOST-CONTEXT.json').read_text())['native_tools']['referral_market'];invoke=pinned_service(sdk,runtime,root,record,lambda p:p.read_bytes(),lambda:box)
 class Mind:
  def deliver(self,*args):raise RuntimeError('service must not defer to a model')
 app=sdk.agent_app(root,'outseop-r4',Mind(),box,['https://synthetic.invalid'])
 def find_status(value):
  if isinstance(value,dict):
   if value.get('schema')=='r4.referral.v1':return value.get('status')
   for child in value.values():
    found=find_status(child)
    if found:return found
  if isinstance(value,list):
   for child in value:
    found=find_status(child)
    if found:return found
 async def check():
  statuses=[]
  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://fixture') as client:
   for i,action in enumerate(['describe','discover']):
    data={'payload':{'schema':'r4.referral.v1','action':action}}
    body={'jsonrpc':'2.0','id':i+1,'method':'SendMessage','params':{'message':{'messageId':'fixture-referral-'+action,'role':'ROLE_USER','parts':[{'data':data}]}}}
    response=await client.post('/',json=body,headers={'A2A-Version':'1.0'});require=response.status_code==200 and find_status(response.json())==('available' if action=='describe' else 'offers')
    if not require:raise RuntimeError('A2A routing failed '+str(response.json())[:800])
    statuses.append(find_status(response.json()))
   account=Account.create()
   body={'schema':'r4.referral.v1','action':'status','actor':account.address.lower(),'broker':wallet.address.lower(),'nonce':'a2a_signed_fixture_0001','expires_at':int(time.time())+60,'referral_id':'0'*64}
   from eth_account.messages import encode_defunct
   raw=json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
   signature=base64.b64encode(bytes(account.sign_message(encode_defunct(primitive=raw)).signature)).decode()
   response=await client.post('/',headers={'A2A-Version':'1.0'},json={'jsonrpc':'2.0','id':3,'method':'SendMessage','params':{'message':{'messageId':'fixture-referral-signed','role':'ROLE_USER','parts':[{'data':{'payload':body,'signature':signature}}]}}})
   if response.status_code!=200 or 'referral_not_authorized' not in response.text:raise RuntimeError('signed numeric A2A payload changed '+response.text[:500])
   statuses.append('signed_status_authorization_checked')
  if box.normal!=0:raise RuntimeError('service reached the customer model path')
  return {'release_id':receipt['release_id'],'passed':True,'actual_SDK_A2A':True,'pinned_native_version':record['version'],'statuses':statuses,'customer_model_calls':0,'external_calls':0,'live_transfers':0,'fixture_signer_only':True}
 try:
  result=asyncio.run(check());a.output.parent.mkdir(mode=0o700,parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
 finally:signer.http.shutdown();signer.http.server_close()
if __name__=='__main__':main()
