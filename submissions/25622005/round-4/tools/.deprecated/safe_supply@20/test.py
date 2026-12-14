import httpx

def test(run, kit):
 orig_get = httpx.get
 orig_post = httpx.post
 calls = []
 class Resp:
  def __init__(self, code, data):
   self.status_code = code
   self._data = data
   self.text = str(data)
  def raise_for_status(self):
   if self.status_code >= 400: raise Exception(f'HTTP {self.status_code}')
  def json(self): return self._data
 def fake_get(url, **kw):
  if '/api/inventory' in url: return Resp(200, {'units': []})
  if '/api/catalog' in url:
   return Resp(200, {'items': [{'sku': 'MILK1', 'name': '우유 500ml', 'category': '식품>유제품>우유', 'cost_price': 2000, 'median_price': 5000}]})
  if '/api/forum' in url:
   return Resp(200, [{'text': '우유 찾았는데 없어서 못 샀어요'}])
  return Resp(404, {})
 def fake_post(url, json=None, **kw):
  calls.append(json)
  if json and 'tx' not in json:
   return Resp(402, {'total': 4000, 'pay': {'to': '0x1111111111111111111111111111111111111111', 'wei': 4000, 'data': '0xabcd'}})
  return Resp(200, {'ok': True})
 httpx.get = fake_get
 httpx.post = fake_post
 try:
  res = run({}, kit)
  assert 'error' not in res, res
  assert res['results'][0]['bought'] == 2, res
  assert len(calls) == 2 and 'tx' in calls[1], calls
 finally:
  httpx.get = orig_get
  httpx.post = orig_post
