"""Forge the referral tool using the original SDK and an isolated ephemeral signer."""
from pathlib import Path
from hashlib import sha256
import argparse,json,os,shutil,sys,socket,subprocess,tempfile

def main():
 p=argparse.ArgumentParser();p.add_argument('--operator',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--previous',type=Path);a=p.parse_args();op=a.operator.resolve();work=a.work.resolve()
 subprocess.run(['ip','link','set','lo','up'],check=True)
 if {name for _,name in socket.if_nameindex()}!={'lo'}:raise RuntimeError('network namespace required')
 sys.path.insert(0,str(op/'kit'));import agent_kit as sdk
 from eth_account import Account
 root=Path(tempfile.mkdtemp(prefix='forge-referral-',dir=op/'runtime'));root.chmod(0o700);(root/'logs').mkdir(mode=0o700)
 permission={'network':['market.ourolabs.ai','rpc-testnet.maroo.io'],'write':['state/r4-referrals'],'identity':['shop'],'wallet':['sign'],'pay_limit':0,'timeout':15}
 proposal={'name':'referral_market','description':'Signed opt-in referral service. Structured actions describe, partner, offer, discover, introduce, settle, paid, status. Success fee 1 percent capped at 1000 credits; no outbound payment or goods checkout.', 'permission':permission,'logic':(work/'logic.py').read_text(),'test':(work/'test.py').read_text()}
 version=1
 if a.previous:
  previous=a.previous.resolve();version=json.loads((previous/'forge.json').read_text())['version']+1
  (root/'tools').mkdir(mode=0o700,exist_ok=True);shutil.copytree(previous,root/'tools/referral_market')
 wallet=sdk.maroo.Wallet.from_hex(Account.create().key.hex());signer=sdk.Signer({'shop':wallet},root)
 ctx={'name':'outseop-r4','market':'https://market.ourolabs.ai','tokens':{},'shop_url':'https://synthetic.invalid','addresses':{'shop':wallet.address},'signer':signer};sdk.mk.LOG_FILE=root/'logs/agent-kit.log'
 class Actor:
  def __init__(self):self.calls=0
  def complete(self,messages,**kwargs):
   self.calls+=1
   return json.dumps({'action':'forge_tool','args':proposal,'thought':'Install the reviewed referral service only after the genuine SDK selftest.'} if self.calls==1 else {'action':'sleep','args':{}})
 try:
  box=sdk.Toolbox(root,ctx);mind=sdk.Mind(root,{'goal':'Forge only the reviewed referral service','max_steps':2,'run_minutes':2},Actor(),box,ctx,['shop']);mind.run_once([])
  record_path=root/'tools/referral_market/forge.json'
  if not record_path.exists():
   print((root/'logs/forge.jsonl').read_text()[-5000:]);raise RuntimeError('forge failed; fixture retained: '+str(root))
  record=json.loads(record_path.read_text());require=all(sha256((record_path.parent/name).read_bytes()).hexdigest()==pin for name,pin in record['sha256'].items())
  if not require or record['version']!=version:raise RuntimeError('forge output drift')
  out=op/('deploy/referral_native_v'+str(version)+'/referral_market');out.parent.mkdir(mode=0o700,exist_ok=False);shutil.copytree(record_path.parent,out)
  safe={'official_Mind':True,'official_forge_tool':True,'official_Toolbox_forge':True,'reviewed_offline_actor':True,'external_model_calls':0,'external_network_interfaces':[],'temporary_signer_only':True,'live_payments':0,'permission':permission,'version':version,'files':{name:sha256((out/name).read_bytes()).hexdigest() for name in ['logic.py','test.py','permission.yml','forge.json']}}
  (work/('FORGE'+str(version)+'-SAFE.json')).write_text(json.dumps(safe,indent=2)+'\n');print(json.dumps(safe))
 finally:signer.http.shutdown();signer.http.server_close()
if __name__=='__main__':main()
