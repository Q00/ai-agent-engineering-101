# usage: forge_tool.py <tool> <new_logic.py>   (shop must be live; same permission and test as current version)
import sys,os,json,urllib.request; sys.path.insert(0,'/home/danayou/agent-market/market-kit'); os.chdir('/home/danayou/agent-market')
import agent_kit as ak, market_kit as mk, forge_runner
from pathlib import Path
name,src=sys.argv[1],sys.argv[2]
d=Path('cheapest-in-town').resolve(); mk.LOG_FILE=d/'logs'/'agent-kit.log'
keys={"shop":mk.load_key(d/"shop_wallet.key"),"buyer":mk.load_key(d/"buyer_wallet.key")}
assert keys['shop'].address=="0xBC7bCb13B19db3DeF7101cFD8aF5bBa4E54C9603"
url=[s for s in json.load(urllib.request.urlopen("https://market.ourolabs.ai/api/board"))['shops'] if s['name']=='cheapest-in-town'][0]['card']['url']
m=mk.Market("https://market.ourolabs.ai",os.environ["MARKET_OWNER"]); m.join("shop","cheapest-in-town",keys["shop"],url)
ctx={"market":m.base,"name":"cheapest-in-town","tokens":{"shop":m.token["shop"]},"addresses":{r:k.address for r,k in keys.items()},"signer":ak.Signer(keys,d),"shop_url":url}
tb=ak.Toolbox(d,ctx); cur=d/'tools'/name
if len(sys.argv)>3:   # new tool: forge_tool.py <tool> <logic.py> <permission.json> <test.py> <description>
    perm=json.load(open(sys.argv[3])); test=open(sys.argv[4]).read(); desc=sys.argv[5]
else:
    meta=forge_runner.parse_permission((cur/'permission.yml').read_text()); perm=meta["permission"]; test=(cur/'test.py').read_text(); desc=meta.get("description","")
print(json.dumps(tb.forge({"name":name,"description":desc,"permission":perm,"logic":open(src).read(),"test":test}),ensure_ascii=False)[:600])
if os.environ.get("DRY_CALL"): print(json.dumps(tb.run(name,"call",json.loads(os.environ["DRY_CALL"])),ensure_ascii=False)[:2000])
