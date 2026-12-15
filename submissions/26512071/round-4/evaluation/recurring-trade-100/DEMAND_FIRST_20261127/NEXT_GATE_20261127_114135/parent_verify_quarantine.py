"""Offline exact-SDK quarantine check; no live signer, HTTP or model."""
import sys,json,pathlib
sys.dont_write_bytecode=True
ROOT=pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT.parents[2]/'scripts/round4'))
import agent_kit
NAME='demand_bound_restock_100'
class DeniedSigner:
    grants=0
    def grant(self,*a,**k):
        self.grants+=1
        raise AssertionError('Signer grant must never be reached')
signer=DeniedSigner()
box=agent_kit.Toolbox.__new__(agent_kit.Toolbox)
box.tools={NAME:{'dir':ROOT/'tools'/NAME}}
box.ctx={'signer':signer}
try:
    box.run(NAME,'run',{'mode':'execute'})
except FileNotFoundError:
    blocked=True
else:
    raise AssertionError('Quarantined cached tool remained runnable')
assert signer.grants==0
fresh=agent_kit.Toolbox.__new__(agent_kit.Toolbox)
fresh.dir=ROOT/'tools';fresh.tools={};fresh.load()
assert NAME not in fresh.tools
result={'cached_tool_blocked_before_capability_grant':blocked,'signer_grants':signer.grants,'fresh_toolbox_excludes_tool':True,'live_requests':0,'live_payments':0}
(pathlib.Path(__file__).parent/'PARENT_QUARANTINE_VERIFIED.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result))
