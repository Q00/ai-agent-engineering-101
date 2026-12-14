import httpx

def test(run, kit):
 orig_get = httpx.get
 class Resp:
  def __init__(self, j, s=200): self._j=j; self.status_code=s; self.text=str(j)
  def raise_for_status(self):
   if self.status_code>=400: raise Exception(self.status_code)
  def json(self): return self._j
 def fake_get(url, headers=None, timeout=20):
  if url.endswith('/api/inventory'):
   return Resp({'units': []})
  if url.endswith('/api/catalog'):
   return Resp({'items': [
    {'sku': 'TOFU1', 'name': '풀무원 연두부 300g', 'category': '신선식품 > 두부', 'cost_price': 2000, 'median_price': 4500},
    {'sku': 'HANWOO1', 'name': '한우 1등급 선물세트 1kg', 'category': '정육 > 한우', 'cost_price': 85000, 'median_price': 100000},
    {'sku': 'HANWOO2', 'name': '한우 1등급 불고기 300g', 'category': '정육 > 한우', 'cost_price': 18000, 'median_price': 22000},
   ]})
  if '/api/forum?role=buyer' in url:
   return Resp({'posts': [
    {'text': '두부랑 콩나물 찾았는데 없어서 아쉽네'},
    {'text': '결제서 등급 확인하셔요'},
   ]})
  return Resp({})
 httpx.get = fake_get
 try:
  res = run({'dry_run': True}, kit)
  details = {d['sku']: d for d in res['candidate_details']}
  assert details['TOFU1']['forum_hits'] == 1, f"TOFU1 should match: {details}"
  assert details['HANWOO1']['forum_hits'] == 0, f"HANWOO1 should not match: {details}"
  assert details['HANWOO2']['forum_hits'] == 0, f"HANWOO2 should not match: {details}"
  assert res['candidates'][0] == 'TOFU1', f"TOFU1 should be first: {res['candidates']}"
 finally:
  httpx.get = orig_get
