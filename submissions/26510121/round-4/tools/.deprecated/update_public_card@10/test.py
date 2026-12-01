import sys,types,json
from pathlib import Path
def test(run,kit):
 p=types.ModuleType('shop.presence')
 class I:
  def __init__(self,**kw): self.__dict__.update(kw)
 p.PUBLIC_CARD_NAME='seochanit'; p.PublicItem=I
 p.card_description=lambda items,now,active_prices=None: 'G3314c8d9 스파게티 수량 '+str(items[0].quantity)+' 가격 '+format(active_prices[0]['price'],',')+' credits' if active_prices else 'G3314c8d9 스파게티 수량 '+str(items[0].quantity)
 s=types.ModuleType('shop'); s.__path__=[]
 old={k:sys.modules.get(k) for k in ('shop','shop.presence')}; sys.modules.update({'shop':s,'shop.presence':p})
 try:
  r=run({},kit); assert r['name']=='seochanit'; assert '수량' in r['description']; assert json.loads(Path('card.json').read_text(encoding='utf-8'))==r
 finally:
  for k,v in old.items():
   if v is None: sys.modules.pop(k,None)
   else: sys.modules[k]=v
