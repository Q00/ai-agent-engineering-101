import json,time
from pathlib import Path
def test(run,kit):
 Path('test_handler_inventory.json').write_text(json.dumps({'units':[{'unit':'test','sku':'G12345678','name':'시험 사과','grade':'B','cost':1000,'expires_at':time.time()+86400}]}));Path('test_prices.json').write_text('{}');Path('test_checkout_locks.json').write_text('{}')
 for text in ['G12345678 결제서 보내주세요','시험 사과 C등급 말고 결제서 부탁','사과 재고 알려주세요']:
  r=run({'text':text},kit);assert not r.get('data') and '결제서' in r['reply'] and '사과' in r['reply']
