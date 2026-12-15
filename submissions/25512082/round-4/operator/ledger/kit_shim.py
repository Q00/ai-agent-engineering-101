import sys,json
from pathlib import Path
OPS=Path('/home/user/student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4')
sys.path.insert(0,str(OPS/'runtime/v5.2')); import market_kit as mk
M='https://market.ourolabs.ai'
m=mk.Market(M,Path('/home/user/.ax-round4-owner').read_text().strip()); key=mk.load_key(OPS/'shop_wallet.key')
shop=next(x for x in m.c.get(M+'/api/shops').json()['shops'] if x['name']=='quick_shelf')
m.join('shop','quick_shelf',key,shop['url'],tries=1)
class K:
    market=M; testing=False
    def token(self,role): return m.token[role]
def inventory():
    inv=m.call('GET','/api/inventory','shop').json(); return inv['units'] if isinstance(inv,dict) else inv
