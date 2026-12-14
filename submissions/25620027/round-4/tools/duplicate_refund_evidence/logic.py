from pathlib import Path
import runpy
import httpx

def run(args,kit):
 h=['0x8417079ddea1b3ac1536dc949ba46c19a967df34f8f523dd718a544ba66b1417','0x752776abda5c4f39835bc7acad989f439d014875fe98c8914cc1156c59bb997b','0x6fff94a151f3ea10de7b809a30a2850ea92392fcaa835f7d7b7a729716657751','0x55fa4fa5292d5fc0bf0d9a06b71e9f48a3b501ca330f04135e1a0769369794fb']
 with httpx.Client(timeout=10,trust_env=False) as c:
  out=[]
  for x in h:
   def rpc(method):
    r=c.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':[x]});r.raise_for_status();return r.json().get('result')
   out.append({'hash':x,'tx':rpc('eth_getTransactionByHash'),'receipt':rpc('eth_getTransactionReceipt')})
  r=c.get(kit.market+'/api/ledger?after=4059');r.raise_for_status()
  return {'wallet':kit.address('shop'),'chain':c.get(kit.market+'/api/chain').json(),'transactions':out,'ledger':[x for x in sealed()['merge'](r.json(),sealed()['read_verified'](Path('state'))) if x.get('seq') in [4061,4064]]}


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))
