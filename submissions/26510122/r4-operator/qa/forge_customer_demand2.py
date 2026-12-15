"""Genuine SDK Mind -> forge_tool -> Toolbox.forge with a reviewed offline actor."""
from pathlib import Path
from hashlib import sha256
import json,os,shutil,sys,tempfile
op=Path(sys.argv[1]).resolve();production='--production' in sys.argv
work=op/'runtime/no-match-audit-20261205';work.mkdir(mode=0o700,parents=True,exist_ok=True)
sys.path.insert(0,str(op/'kit'));import agent_kit as sdk
os.umask(0o077)
if production:root=op.parent/'round-4'
else:
 root=Path(tempfile.mkdtemp(prefix='demand2-forge-',dir=op/'runtime'))
 for name in ['logs','.kit','tools']:(root/name).mkdir()
 baseline=op.parent/'round-4/tools/customer_demand'
 if json.loads((baseline/'forge.json').read_text())['version']!=1:
  baseline=op.parent/'round-4/tools/.deprecated/customer_demand@1'
 shutil.copytree(baseline,root/'tools/customer_demand')
old=json.loads((root/'tools/customer_demand/forge.json').read_text())
if old['version']!=1 or (root/'tools/.deprecated/customer_demand@1').exists():raise RuntimeError('unexpected demand baseline/history')
permission=sdk.forge_runner.parse_permission((root/'tools/customer_demand/permission.yml').read_text())['permission']
if permission.get('wallet') or permission.get('network') or permission.get('identity') or permission.get('pay_limit',0):raise RuntimeError('demand must have no financial capability')
logic_path=work/'customer_demand2_logic.py'
test_path=work/'customer_demand2_test.py'
if not logic_path.exists():logic_path=op/'deploy/customer_demand_native_v2/logic.py'
if not test_path.exists():test_path=op/'deploy/customer_demand_native_v2/test.py'
proposal={'name':'customer_demand','description':'Count source-bound customer product demand, including a single Korean syllable. Preserve existing statistics and privacy; no purchase or wallet authority.',
          'permission':permission,'logic':logic_path.read_text(),'test':test_path.read_text()}
class NoWallet:
 url=None
 def grant(self,*args):return None
class ReviewedActor:
 def __init__(self):self.calls=0
 def complete(self,messages,**options):
  self.calls+=1
  return json.dumps({'thought':'Apply the reviewed deterministic demand recorder fix; test before loading.','action':'forge_tool','args':proposal} if self.calls==1 else {'action':'sleep','args':{'seconds':300}},ensure_ascii=False)
ctx={'market':'https://synthetic-local.invalid','name':'outseop-r4','tokens':{},'addresses':{},'signer':NoWallet()}
sdk.mk.LOG_FILE=work/('production-sdk-forge-private.log' if production else 'fixture-sdk-forge-private.log')
box=sdk.Toolbox(root,ctx);actor=ReviewedActor()
mind=sdk.Mind(root,{'goal':'Install only the reviewed no-wallet customer demand repair','max_steps':2,'run_minutes':2},actor,box,ctx,[])
mind.run_once([])
new=json.loads((root/'tools/customer_demand/forge.json').read_text())
if new['version']!=2:raise RuntimeError('forge did not produce v2')
for name,digest in new['sha256'].items():
 if sha256((root/'tools/customer_demand'/name).read_bytes()).hexdigest()!=digest:raise RuntimeError('forge integrity')
result={'official_Mind':True,'official_forge_tool':True,'official_Toolbox_forge':True,'external_model_calls':0,'reviewed_actor':True,'version':2,'production':production,'wallet_calls':0,'permission':permission,'root':str(root)}
(work/('PRODUCTION-FORGE-PRIVATE.json' if production else 'FIXTURE-FORGE-SAFE.json')).write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
