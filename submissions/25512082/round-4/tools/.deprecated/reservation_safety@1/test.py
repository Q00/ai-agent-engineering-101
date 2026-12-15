def test(run,kit):
 import hashlib
 h=hashlib.sha256(b'jwt').hexdigest()
 p={'op':'payment','tx':'0x1','sender':'0xabc','hash':h}
 r=run({'events':[{'op':'offer','jwt':'jwt','unit':'u'}, {'op':'release'},p,{'op':'refund','tx':'0x1','to':'0xabc','receipt_final':True,'gas_wei':7},{'op':'refund','tx':'0x1','to':'0xabc','receipt_final':True,'gas_wei':7}]},kit)
 assert not r['release_enabled'] and not r['automatic_refund_enabled'] and not r['events_result']['released']
 assert h in r['events_result']['offers'] and r['events_result']['refunds']==['0x1'] and r['events_result']['blocked']
 r=run({'events':[p,{'op':'settle','tx':'0x1'},{'op':'refund','tx':'0x1','to':'0xabc','receipt_final':True,'gas_wei':7}]},kit)
 assert r['events_result']['refunds']==[] and r['events_result']['blocked']
 r=run({'events':[p,{'op':'refund','tx':'0x1','to':'0xdef','receipt_final':True,'gas_wei':7}]},kit)
 assert r['events_result']['refunds']==[]
