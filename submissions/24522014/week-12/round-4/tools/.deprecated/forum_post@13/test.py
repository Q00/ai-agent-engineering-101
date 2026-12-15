import time
def test(run,kit):
 now=int(time.time())
 def u(s,h,cost=5000,lp=9900):
  return {'sku':s,'name':'시험식품 '+s+' 열네글자넘는이름','kind':'food','cost':cost,'list_price':lp,'supplied_at':now-600,'expires_at':now+int(h*3600),'grade':'B'}
 urgent=[u('U'+str(i),12+i) for i in range(6)]
 others=[u('N'+str(i),60+i) for i in range(7)]
 r=run({'test_units':urgent+others},kit)
 assert r['ok'] and r['mode']=='food', r
 assert r['text'].count('오늘 드실 분께')==4, r
 assert r['text'].count('기한')==5, r
 assert len(r['text'])<=400
 assert all(p>=f for p,f in r['prices']), r
 r=run({'test_units':others},kit)
 assert r['ok'] and r['text'].count('오늘 드실 분께')==0 and r['text'].count('기한')==5, r
 r=run({'test_units':urgent},kit)
 assert r['ok'] and r['text'].count('오늘 드실 분께')==5, r
 r=run({'test_units':urgent[:1]+others},kit)
 assert r['ok'] and r['text'].count('오늘 드실 분께')==1 and r['text'].count('기한')==5, r
 r=run({'test_units':[u('X',12,cost=20000,lp=10000)]},kit)
 assert r['ok'] and r['prices'][0][0]>=r['prices'][0][1]>20000, r
 r=run({'test_units':[u('E',-1)]},kit)
 assert not r['ok'] and r['reason']=='no_inventory', r
 goods=[{'sku':'G00327e80','name':'[다우닝] 플라나 소파','kind':'goods','grade':'A','expires_at':None},{'sku':'G000f6cda','name':'지나송 암막커튼','kind':'goods','grade':'A','expires_at':None},{'sku':'G000f6cda','name':'지나송 암막커튼','kind':'goods','grade':'B','expires_at':None}]
 r=run({'test_units':goods+others,'test_goods':True},kit)
 assert r['ok'] and r['mode']=='goods' and '190,000' in r['text'] and '35,000' in r['text'] and 'A/B' in r['text'], r
