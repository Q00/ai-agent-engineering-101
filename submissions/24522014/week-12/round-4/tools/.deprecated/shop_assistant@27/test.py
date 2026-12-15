def test(run, kit):
 class K:
  testing = True
  name = 'x'
  shop_url = 'http://x'
  market = 'http://127.0.0.1:9'
  def token(self, r): return 'x'
  def sign_jwt(self, p, r): return 'jwt'
 k = K()
 cases = {'송금했는데 못 받았어요': True, '환불해 주세요': True, '보증 처리해 주세요': True, '계란 20구 재고와 가격, 보증되는 결제서 부탁해요': False, '정산 가능한 checkout 주세요 우유 있나요': False}
 for t, want in cases.items():
  r = run({'text': t}, k)
  got = isinstance(r, dict) and r.get('defer') is True
  if got != want: raise AssertionError(t)
 return True
