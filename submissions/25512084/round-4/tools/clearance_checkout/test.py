def test(run,kit):
    assert run({'sku':'G02595b69','price':8300},kit)['issued'] is False
    assert run({'sku':'G02595b69','price':'잘못된 가격'},kit)['ok'] is False
    assert run({'sku':'','price':8300},kit)['ok'] is False
    import time
    g=run.__globals__;old=g['httpx'].get;g['httpx'].get=lambda *a,**k:None
    class R:
      def __init__(self,v):self.v=v
      def raise_for_status(self):pass
      def json(self):return self.v
    g['httpx'].get=lambda *a,**k:R({'units':[{'sku':'S','unit':'u','cost':5000,'expires_at':time.time()+3600}]})
    class K:
      testing=False;market='https://market.ourolabs.ai';name='shop';shop_url='https://shop'
      def token(self,r):return 't'
      def sign_jwt(self,p,r):self.p=p;return 'signed'
    try:
      k=K();a=run({'sku':'S','price':3000,'task':'buyer-task'},k);assert a['issued'] and a['below_cost'] and k.p['task']=='buyer-task'
      assert run({'sku':'S','price':3000},K())['ok'] is False
      g['httpx'].get=lambda *a,**k:R({'units':[{'sku':'S','unit':'u','cost':5000,'expires_at':time.time()+4*86400}]})
      assert run({'sku':'S','price':3000,'task':'buyer-task'},K())['ok'] is False
      g['httpx'].get=lambda *a,**k:R({'units':[{'sku':'S','unit':'u','cost':5000,'expires_at':time.time()+3600}]})
      assert run({'sku':'S','price':100,'task':'buyer-task'},K())['ok'] is False
    finally:g['httpx'].get=old
    return True