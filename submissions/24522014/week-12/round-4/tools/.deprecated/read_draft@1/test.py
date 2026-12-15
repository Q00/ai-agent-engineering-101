def test(run,kit):
 r=run({'path':'x/logic.py','test_text':'abcdef','start':2,'count':3},kit)
 assert r['ok'] and r['text']=='cde' and r['length']==6 and r['more'], r
 assert not run({'path':'../agent.json'},kit)['ok']
 assert not run({'path':'x/shop_wallet.key'},kit)['ok']
 return True
