from unittest.mock import patch
from pathlib import Path
def test(run,kit):
 class R:
  def raise_for_status(self):pass
  def json(self):return {'units':[]}
 Path('test_prices.json').write_text('{}')
 with patch('httpx.get',return_value=R()):
  for t in ('고등어 결제서 주세요','상품 구매',''):
   r=run({'text':t},kit);assert '결제서 발급을 잠시 중지' in r['reply'] and not r.get('data')
