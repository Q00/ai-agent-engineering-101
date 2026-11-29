def test(run,kit):
 r=run({},kit);assert r['file']=='test_card.json' and r['available']<=r['inventory'] and r['url']==kit.shop_url.rstrip('/') and '서명 결제서' in r['description']
