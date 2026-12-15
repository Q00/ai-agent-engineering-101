def test(run,kit):
 from logic import expiry_text,keywords,price
 assert run({'text':'환불 문의'},kit)=={'defer':True}
 assert '두부' in keywords('두부와 된장 있어요')
 assert '2026-12-03 12:02 KST' in expiry_text(1796266960,1796195078)
 assert price({'sku':'Gab7c8b3d','list_price':12900})==7490
