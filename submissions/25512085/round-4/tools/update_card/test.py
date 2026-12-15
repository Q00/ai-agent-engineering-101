import json
from pathlib import Path
def test(run,kit):
 g=run.__globals__;old=g['httpx'].get
 class R:
  def raise_for_status(self):pass
  def json(self):return {'units':[{'sku':'G00c60e91','name':'UCC 하와이 코나 커피 337ml'},{'sku':'G0746760c','name':'동서 둥굴레차 50T'},{'sku':'Gx','name':'기타 상품'}]}
 g['httpx'].get=lambda *a,**k:R()
 try:
  x=run({},kit);assert x['ok'] and x['products'][:2]==['동서 둥굴레차','UCC 커피'];assert '즉시 checkout_jwt' in x['description'];assert json.loads(Path('card.json').read_text(encoding='utf-8'))['name']=='온종일마트'
 finally:g['httpx'].get=old
