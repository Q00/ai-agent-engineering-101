def test(run,kit):
 assert run({'_price_test':{'list_price':10000,'cost':5000}},kit)==7800
 assert run({'_price_test':{'list_price':10000,'cost':9000}},kit)==9300
 assert run({'text':'무엇을 추천해 주세요?'},kit).get('defer') is True
 assert run({'text':'환불하고 싶어요'},kit).get('defer') is True
 return 'ok'
